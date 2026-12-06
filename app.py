import os
import shutil
import uuid
import threading
from datetime import datetime
import webview
from flask import Flask, render_template, request, redirect, url_for, session, send_file
from config.database_manager import DatabaseManager
from config.settings import JOURS_SEMAINE, CRENEAUX_HORAIRES
from controllers.auth_controller import AuthController
from controllers.admin_controller import AdminController
from controllers.prof_controller import ProfController
from controllers.etud_controller import EtudController
from services.export_service import ExportService

app = Flask(__name__)
app.secret_key = "UNIV_tanger_secret_key_2026"

db = DatabaseManager(db_folder="database")
auth_ctrl = AuthController(db)
export_service = ExportService(db)
main_window = None


def get_referentiels():
    users = {str(u.get("id")): f"{u.get('prenom', '')} {u.get('nom', '')}".strip() for u in db.get_all("utilisateurs")}
    enseignants = []
    for e in db.get_all("enseignants"):
        uid = str(e.get("utilisateur_id", e.get("id")))
        enseignants.append({
            "id": e.get("id"),
            "nom": users.get(uid, e.get("nom", e.get("id")))
        })
    return {
        "filieres": db.get_all("filieres"),
        "groupes": db.get_all("groupes"),
        "salles": db.get_all("salles"),
        "matieres": db.get_all("matieres"),
        "enseignants": enseignants,
    }


def enrichir_seances(seances):
    matieres = {str(m.get("id")): m.get("nom", m.get("id")) for m in db.get_all("matieres")}
    salles = {str(s.get("id")): s.get("nom", s.get("id")) for s in db.get_all("salles")}
    filieres = {str(f.get("id")): f.get("nom", f.get("id")) for f in db.get_all("filieres")}
    groupes_obj = {str(g.get("id")): g for g in db.get_all("groupes")}
    users = {str(u.get("id")): f"{u.get('prenom', '')} {u.get('nom', '')}".strip() for u in db.get_all("utilisateurs")}
    profs = {
        str(e.get("id")): users.get(str(e.get("utilisateur_id", e.get("id"))), e.get("nom", e.get("id")))
        for e in db.get_all("enseignants")
    }

    res = []
    for s in seances:
        item = dict(s)
        grp = groupes_obj.get(str(s.get("groupe_id")), {})
        fid = s.get("filiere_id") or grp.get("filiere_id", "")
        item["filiere_id"] = fid
        item["filiere_nom"] = filieres.get(str(fid), fid)
        item["matiere_nom"] = matieres.get(str(s.get("matiere_id")), s.get("matiere_id", ""))
        item["salle_nom"] = salles.get(str(s.get("salle_id")), s.get("salle_id", ""))
        item["groupe_nom"] = grp.get("nom", s.get("groupe_id", ""))
        item["enseignant_nom"] = profs.get(str(s.get("enseignant_id")), s.get("enseignant_id", ""))
        res.append(item)
    return res


def verifier_conflit_seance(jour, creneau, salle_id, enseignant_id, groupe_id):
    for s in db.get_all("seances"):
        if s.get("statut") != "confirmee":
            continue
        if s.get("jour") == jour and s.get("creneau") == creneau:
            if str(s.get("salle_id")) == str(salle_id):
                return f"Conflit Salle : la salle {salle_id} est déjà occupée le {jour} ({creneau})."
            if str(s.get("enseignant_id")) == str(enseignant_id):
                return f"Conflit Enseignant : l'enseignant {enseignant_id} assure déjà un cours le {jour} ({creneau})."
            if str(s.get("groupe_id")) == str(groupe_id):
                return f"Conflit Groupe : le groupe {groupe_id} a déjà une séance le {jour} ({creneau})."
    return None


def get_current_user():
    if "email" not in session or "mdp" not in session:
        return None
    succes, _, user = auth_ctrl.se_connecter(session["email"], session["mdp"])
    return user if succes else None


@app.route("/", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        email = request.form.get("email")
        mdp = request.form.get("mdp")
        succes, message, user = auth_ctrl.se_connecter(email, mdp)
        if succes:
            session.clear()
            session["email"] = email.strip().lower()
            session["mdp"] = mdp
            session["role"] = user.role
            return redirect(url_for("dashboard"))
        error = message
    return render_template("login.html", error=error)


@app.route("/dashboard")
def dashboard():
    user = get_current_user()
    if not user:
        return redirect(url_for("login"))

    msg = request.args.get("msg")
    err = request.args.get("err")
    filiere_selectionnee = request.args.get("filiere_id", "")
    stats, demandes, mes_demandes = None, [], []
    etudiants_liste, enseignants_liste = [], []

    if user.role == "administrateur":
        admin_ctrl = AdminController(db)
        seances = db.find("seances", statut="confirmee")
        if filiere_selectionnee:
            groupe_to_filiere = {str(g.get("id")): g.get("filiere_id") for g in db.get_all("groupes")}
            seances = [
                s for s in seances
                if (s.get("filiere_id") or groupe_to_filiere.get(str(s.get("groupe_id")))) == filiere_selectionnee
            ]
        stats = admin_ctrl.statistiques_occupation()
        demandes = admin_ctrl.lister_demandes_reservation()
        etudiants_liste = admin_ctrl.lister_etudiants()
        enseignants_liste = admin_ctrl.lister_enseignants()
    elif user.role == "enseignant":
        seances = ProfController(db, user).consulter_emploi_du_temps()
        prof_id = getattr(user, "enseignant_id", None) or next(
            (e["id"] for e in db.get_all("enseignants") if str(e.get("utilisateur_id")) == str(user.id)),
            user.id
        )
        mes_demandes = [r for r in db.get_all("reservations") if str(r.get("enseignant_id")) == str(prof_id)]
    else:
        seances = EtudController(db, user).consulter_emploi_du_temps()

    return render_template(
        "dashboard.html",
        nom=user.nom_complet(),
        role=user.role,
        seances=enrichir_seances(seances),
        stats=stats,
        demandes=demandes,
        mes_demandes=mes_demandes,
        etudiants_liste=etudiants_liste,
        enseignants_liste=enseignants_liste,
        msg=msg,
        err=err,
        jours=JOURS_SEMAINE,
        creneaux=CRENEAUX_HORAIRES,
        salles_trouvees=None,
        filiere_selectionnee=filiere_selectionnee,
        ref=get_referentiels(),
    )


# --- ACTIONS ADMINISTRATEUR ---
@app.route("/admin/backup")
def admin_backup():
    user = get_current_user()
    if not user or user.role != "administrateur":
        return redirect(url_for("login"))
    horodatage = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = os.path.join("backups", f"db_{horodatage}")
    shutil.copytree("database", dest, dirs_exist_ok=True)
    return redirect(url_for("dashboard", msg=f"Sauvegarde créée dans {dest}"))


@app.route("/admin/generer", methods=["POST"])
def admin_generer():
    user = get_current_user()
    if not user or user.role != "administrateur":
        return redirect(url_for("login"))
    filiere_id = request.form.get("filiere_id")
    res = AdminController(db).lancer_generation_edt(filiere_id)
    return redirect(url_for("dashboard", filiere_id=filiere_id, msg=f"{res['creees']} séance(s) générée(s) automatiquement."))


@app.route("/admin/ajouter_seance", methods=["POST"])
def admin_ajouter_seance():
    user = get_current_user()
    if not user or user.role != "administrateur":
        return redirect(url_for("login"))

    jour = request.form.get("jour")
    creneau = request.form.get("creneau")
    type_seance = request.form.get("type_seance")
    matiere_id = request.form.get("matiere_id")
    enseignant_id = request.form.get("enseignant_id")
    groupe_id = request.form.get("groupe_id")
    salle_id = request.form.get("salle_id")

    grp = db.get_by_id("groupes", groupe_id)
    filiere_id = request.form.get("filiere_id") or (grp.get("filiere_id", "") if grp else "")

    conflit = verifier_conflit_seance(jour, creneau, salle_id, enseignant_id, groupe_id)
    if conflit:
        return redirect(url_for("dashboard", filiere_id=filiere_id, err=conflit))

    seances = db.get_all("seances")
    seances.append({
        "id": f"SEA_{uuid.uuid4().hex[:6].upper()}",
        "filiere_id": filiere_id,
        "jour": jour,
        "creneau": creneau,
        "type_seance": type_seance,
        "matiere_id": matiere_id,
        "enseignant_id": enseignant_id,
        "groupe_id": groupe_id,
        "salle_id": salle_id,
        "statut": "confirmee",
    })
    db.save_all("seances", seances)
    return redirect(url_for("dashboard", filiere_id=filiere_id, msg="Séance ajoutée sans conflit."))


@app.route("/admin/supprimer_seance/<seance_id>")
def admin_supprimer_seance(seance_id):
    user = get_current_user()
    if not user or user.role != "administrateur":
        return redirect(url_for("login"))
    seances = [s for s in db.get_all("seances") if str(s.get("id")) != str(seance_id)]
    db.save_all("seances", seances)
    return redirect(url_for("dashboard", msg="Séance supprimée du planning."))


@app.route("/admin/ajouter_salle", methods=["POST"])
def admin_ajouter_salle():
    user = get_current_user()
    if not user or user.role != "administrateur":
        return redirect(url_for("login"))
    eq = [e.strip() for e in request.form.get("equipements", "").split(",") if e.strip()]
    AdminController(db).ajouter_salle(
        request.form.get("id"),
        request.form.get("nom"),
        request.form.get("type"),
        int(request.form.get("capacite")),
        eq,
    )
    return redirect(url_for("dashboard", msg="Salle ajoutée avec succès."))


@app.route("/admin/ajouter_etudiant", methods=["POST"])
def admin_ajouter_etudiant():
    user = get_current_user()
    if not user or user.role != "administrateur":
        return redirect(url_for("login"))
    ok, message = AdminController(db).ajouter_etudiant(
        request.form.get("nom", ""),
        request.form.get("prenom", ""),
        request.form.get("email", ""),
        request.form.get("mot_de_passe", ""),
        request.form.get("cne", ""),
        request.form.get("filiere_id", ""),
        request.form.get("groupe_id", ""),
    )
    return redirect(url_for("dashboard", msg=message if ok else None, err=None if ok else message))


@app.route("/admin/ajouter_enseignant", methods=["POST"])
def admin_ajouter_enseignant():
    user = get_current_user()
    if not user or user.role != "administrateur":
        return redirect(url_for("login"))
    ok, message = AdminController(db).ajouter_enseignant(
        request.form.get("nom", ""),
        request.form.get("prenom", ""),
        request.form.get("email", ""),
        request.form.get("mot_de_passe", ""),
        request.form.get("departement", ""),
        request.form.get("specialite", ""),
    )
    return redirect(url_for("dashboard", msg=message if ok else None, err=None if ok else message))


@app.route("/admin/supprimer_utilisateur/<utilisateur_id>")
def admin_supprimer_utilisateur(utilisateur_id):
    user = get_current_user()
    if not user or user.role != "administrateur":
        return redirect(url_for("login"))
    _, message = AdminController(db).supprimer_utilisateur(utilisateur_id)
    return redirect(url_for("dashboard", msg=message))


@app.route("/admin/reservation/<res_id>/<decision>")
def admin_decision_res(res_id, decision):
    user = get_current_user()
    if not user or user.role != "administrateur":
        return redirect(url_for("login"))
    _, msg = AdminController(db).traiter_reservation(res_id, decision)
    return redirect(url_for("dashboard", msg=msg))


# --- EXPORTS CIBLÉS + DIALOGUE WINDOWS ---
@app.route("/export/<fmt>")
def export_edt(fmt):
    user = get_current_user()
    if not user:
        return redirect(url_for("login"))

    if user.role == "administrateur":
        seances = db.find("seances", statut="confirmee")
        filiere_id = request.args.get("filiere_id")
        groupe_id = request.args.get("groupe_id")
        if filiere_id:
            groupe_to_filiere = {str(g.get("id")): g.get("filiere_id") for g in db.get_all("groupes")}
            seances = [
                s for s in seances
                if (s.get("filiere_id") or groupe_to_filiere.get(str(s.get("groupe_id")))) == filiere_id
            ]
        if groupe_id:
            seances = [s for s in seances if str(s.get("groupe_id")) == str(groupe_id)]
    elif user.role == "enseignant":
        seances = ProfController(db, user).consulter_emploi_du_temps()
    else:
        seances = EtudController(db, user).consulter_emploi_du_temps()

    if fmt == "pdf":
        chemin_temp = export_service.exporter_pdf(seances)
        ext, filtre = "pdf", ("Fichiers PDF (*.pdf)",)
    elif fmt == "excel":
        chemin_temp = export_service.exporter_excel(seances)
        ext, filtre = "xlsx", ("Fichiers Excel (*.xlsx)",)
    else:
        chemin_temp = export_service.exporter_image(seances)
        ext, filtre = "png", ("Images PNG (*.png)",)

    if main_window is not None:
        nom_defaut = f"Emploi_Du_Temps_UNIV_{datetime.now().strftime('%Y%m%d')}.{ext}"
        destination = main_window.create_file_dialog(
            webview.SAVE_DIALOG,
            save_filename=nom_defaut,
            file_types=filtre
        )
        if destination:
            dest_path = destination[0] if isinstance(destination, (list, tuple)) else destination
            shutil.copyfile(chemin_temp, dest_path)
            return redirect(url_for("dashboard", msg=f"Export enregistré : {os.path.basename(dest_path)}"))
        return redirect(url_for("dashboard", msg="Exportation annulée."))

    return send_file(chemin_temp, as_attachment=True)


# --- ACTIONS ENSEIGNANT & ÉTUDIANT ---
@app.route("/rechercher_salle", methods=["POST"])
def rechercher_salle():
    user = get_current_user()
    if not user:
        return redirect(url_for("login"))

    jour = request.form.get("jour")
    creneau = request.form.get("creneau")
    cap = int(request.form.get("capacite", 1))
    eq = [e.strip() for e in request.form.get("equipements", "").split(",") if e.strip()]

    if user.role == "enseignant":
        ctrl = ProfController(db, user)
        salles = ctrl.rechercher_salle(jour, creneau, cap, eq)
        seances = ctrl.consulter_emploi_du_temps()
    elif user.role == "etudiant":
        ctrl = EtudController(db, user)
        salles = ctrl.rechercher_salle_revision(jour, creneau, cap)
        seances = ctrl.consulter_emploi_du_temps()
    else:
        return redirect(url_for("dashboard", msg="Réservé aux enseignants et étudiants."))

    return render_template(
        "dashboard.html",
        nom=user.nom_complet(),
        role=user.role,
        seances=enrichir_seances(seances),
        stats=None,
        demandes=[],
        mes_demandes=[],
        etudiants_liste=[],
        enseignants_liste=[],
        msg=None,
        err=None,
        jours=JOURS_SEMAINE,
        creneaux=CRENEAUX_HORAIRES,
        salles_trouvees=salles,
        jour_selectionne=jour,
        creneau_selectionne=creneau,
        filiere_selectionnee="",
        ref=get_referentiels(),
    )


@app.route("/prof/reserver", methods=["POST"])
def prof_reserver():
    user = get_current_user()
    if not user or user.role != "enseignant":
        return redirect(url_for("login"))
    msg = ProfController(db, user).demander_reservation(
        request.form.get("groupe_id"),
        request.form.get("salle_id"),
        request.form.get("date"),
        request.form.get("creneau"),
        request.form.get("motif"),
    )
    return redirect(url_for("dashboard", msg=msg))


@app.route("/prof/indisponibilite", methods=["POST"])
def prof_indispo():
    user = get_current_user()
    if not user or user.role != "enseignant":
        return redirect(url_for("login"))
    msg = ProfController(db, user).signaler_indisponibilite_et_reajuster(
        request.form.get("jour"), request.form.get("creneau"), request.form.get("motif")
    )
    return redirect(url_for("dashboard", msg=msg))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


def start_server():
    app.run(host="127.0.0.1", port=5000, use_reloader=False)


if __name__ == "__main__":
    t = threading.Thread(target=start_server, daemon=True)
    t.start()
    main_window = webview.create_window("UNIV Mon Campus", "http://127.0.0.1:5000", width=1380, height=860)
    webview.start()