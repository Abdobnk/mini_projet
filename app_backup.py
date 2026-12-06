from flask import Flask, render_template_string, request, redirect, url_for, session, send_file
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

# --- TEMPLATES HTML ---
LOGIN_HTML = """
<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <title>Connexion - Emplois du Temps UNIV</title>
    <style>
        body { font-family: 'Segoe UI', Arial, sans-serif; background: #1e272e; color: white; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; }
        .card { background: #2f3640; padding: 35px; border-radius: 12px; width: 370px; box-shadow: 0 8px 25px rgba(0,0,0,0.4); }
        h2 { margin-top: 0; text-align: center; }
        input, button { width: 100%; padding: 11px; margin: 8px 0; border-radius: 6px; border: none; box-sizing: border-box; }
        button { background: #0984e3; color: white; font-weight: bold; cursor: pointer; font-size: 15px; }
        button:hover { background: #74b9ff; }
        .err { color: #ff7675; font-size: 14px; text-align: center; }
    </style>
</head>
<body>
    <div class="card">
        <h2>Emplois du Temps - UNIV</h2>
        {% if error %}<p class="err">{{ error }}</p>{% endif %}
        <form method="POST">
            <input type="email" name="email" placeholder="Email universitaire" required>
            <input type="password" name="mdp" placeholder="Mot de passe" required>
            <button type="submit">Se connecter</button>
        </form>
    </div>
</body>
</html>
"""

DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <title>Espace {{ role|capitalize }} - UNIV</title>
    <style>
        body { font-family: 'Segoe UI', Arial, sans-serif; background: #f1f2f6; margin: 0; padding: 20px; color: #2f3542; }
        .header { display: flex; justify-content: space-between; align-items: center; background: #273c75; color: white; padding: 15px 25px; border-radius: 8px; }
        .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 20px; margin-top: 20px; }
        .box { background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); }
        h3 { margin-top: 0; color: #192a56; border-bottom: 2px solid #f1f2f6; padding-bottom: 8px; }
        input, select { width: 100%; padding: 8px; margin: 6px 0; border: 1px solid #dcdde1; border-radius: 5px; box-sizing: border-box; }
        .btn { background: #0097e6; color: white; padding: 9px 14px; border: none; border-radius: 5px; cursor: pointer; text-decoration: none; display: inline-block; font-size: 14px; margin-top: 5px; }
        .btn-green { background: #44bd32; }
        .btn-red { background: #e84118; }
        .btn-orange { background: #e1b12c; color: #1e272e; font-weight: bold; }
        table { width: 100%; border-collapse: collapse; margin-top: 10px; background: white; }
        th, td { border: 1px solid #dcdde1; padding: 10px; text-align: center; font-size: 14px; }
        th { background: #40739e; color: white; }
        .alert { background: #dff9fb; border-left: 5px solid #00a8ff; padding: 12px; margin-top: 15px; border-radius: 4px; font-weight: bold; }
    </style>
</head>
<body>
    <div class="header">
        <div><strong>{{ nom }}</strong> â€” Profil : {{ role|upper }}</div>
        <a href="/logout" class="btn btn-red">DÃ©connexion</a>
    </div>

    {% if msg %}<div class="alert">{{ msg }}</div>{% endif %}

    <!-- ==================== ESPACE ADMINISTRATEUR ==================== -->
    {% if role == 'administrateur' %}
    <div class="grid">
        <div class="box">
            <h3>1. GÃ©nÃ©ration Automatique & Exports</h3>
            <form method="POST" action="/admin/generer">
                <label>ID FiliÃ¨re :</label>
                <input type="text" name="filiere_id" value="FIL_01" required>
                <button type="submit" class="btn btn-green">GÃ©nÃ©rer Emploi du Temps</button>
            </form>
            <hr>
            <p><strong>TÃ©lÃ©charger l'EDT :</strong></p>
            <a href="/export/pdf" class="btn">PDF</a>
            <a href="/export/excel" class="btn btn-green">Excel</a>
            <a href="/export/image" class="btn btn-orange">Image PNG</a>
        </div>

        <div class="box">
            <h3>2. Ajouter une Salle / Bloquer Plage</h3>
            <form method="POST" action="/admin/ajouter_salle">
                <input type="text" name="id" placeholder="ID (ex: SAL_04)" required>
                <input type="text" name="nom" placeholder="Nom (ex: Salle C1)" required>
                <select name="type">
                    <option value="Salle TD">Salle TD</option>
                    <option value="Salle TP">Salle TP</option>
                    <option value="AmphithÃ©Ã¢tre">AmphithÃ©Ã¢tre</option>
                </select>
                <input type="number" name="capacite" placeholder="CapacitÃ© (ex: 40)" required>
                <input type="text" name="equipements" placeholder="Ã‰quipements (ex: videoprojecteur, pc_python)">
                <button type="submit" class="btn">Ajouter Salle</button>
            </form>
        </div>

        <div class="box">
            <h3>3. Statistiques & Occupation</h3>
            <p>SÃ©ances confirmÃ©es : <strong>{{ stats.total_seances }}</strong></p>
            <p>Taux d'occupation global : <strong>{{ stats.taux_occupation_global }}%</strong></p>
            <ul>
                {% for creneau, nb in stats.charge_par_creneau.items() %}
                    <li>{{ creneau }} : {{ nb }} salle(s)</li>
                {% endfor %}
            </ul>
        </div>
    </div>

    <div class="box" style="margin-top: 20px;">
        <h3>4. Demandes de RÃ©servation en Attente (Rattrapages)</h3>
        {% if demandes %}
        <table>
            <tr><th>ID</th><th>Enseignant</th><th>Groupe</th><th>Salle</th><th>Date</th><th>CrÃ©neau</th><th>Motif</th><th>Action</th></tr>
            {% for d in demandes %}
            <tr>
                <td>{{ d.id }}</td><td>{{ d.enseignant_id }}</td><td>{{ d.groupe_id }}</td>
                <td>{{ d.salle_id }}</td><td>{{ d.date }}</td><td>{{ d.creneau }}</td><td>{{ d.motif }}</td>
                <td>
                    <a href="/admin/reservation/{{ d.id }}/validee" class="btn btn-green">Valider</a>
                    <a href="/admin/reservation/{{ d.id }}/rejetee" class="btn btn-red">Rejeter</a>
                </td>
            </tr>
            {% endfor %}
        </table>
        {% else %}
            <p>Aucune demande en attente.</p>
        {% endif %}
    </div>
    {% endif %}

    <!-- ==================== ESPACE ENSEIGNANT ==================== -->
    {% if role == 'enseignant' %}
    <div class="grid">
        <div class="box">
            <h3>1. Rechercher une Salle Vacante</h3>
            <form method="POST" action="/rechercher_salle">
                <select name="jour">
    {% for j in jours %}
        <option value="{{ j }}"
            {% if jour_selectionne == j %}selected{% endif %}>
            {{ j }}
        </option>
    {% endfor %}
</select>

<select name="creneau">
    {% for c in creneaux %}
        <option value="{{ c }}"
            {% if creneau_selectionne == c %}selected{% endif %}>
            {{ c }}
        </option>
    {% endfor %}
</select>
                <input type="number" name="capacite" value="20" placeholder="CapacitÃ© minimale" required>
                <input type="text" name="equipements" placeholder="Ã‰quipements (ex: videoprojecteur)">
                <button type="submit" class="btn">Chercher</button>
            </form>
            {% if salles_trouvees is not none %}
                <p><strong>Salles disponibles :</strong></p>
                <ul>
                {% for s in salles_trouvees %}
                    <li>{{ s.id }} - {{ s.nom }} (Cap: {{ s.capacite }}, Ã‰quip: {{ s.equipements }})</li>
                {% else %}
                    <li>Aucune salle disponible.</li>
                {% endfor %}
                </ul>
            {% endif %}
        </div>

        <div class="box">
            <h3>2. Demande de RÃ©servation (Rattrapage)</h3>
            <form method="POST" action="/prof/reserver">
                <input type="text" name="groupe_id" placeholder="ID Groupe (ex: GRP_02)" required>
                <input type="text" name="salle_id" placeholder="ID Salle (ex: SAL_03)" required>
                <input type="date" name="date" required>
                <select name="creneau">{% for c in creneaux %}<option value="{{ c }}">{{ c }}</option>{% endfor %}</select>
                <input type="text" name="motif" placeholder="Motif (ex: Rattrapage TP)" required>
                <button type="submit" class="btn btn-green">Soumettre la demande</button>
            </form>
        </div>

        <div class="box">
            <h3>3. Signaler une IndisponibilitÃ©</h3>
            <p><small>DÃ©place automatiquement vos sÃ©ances impactÃ©es vers un crÃ©neau libre.</small></p>
            <form method="POST" action="/prof/indisponibilite">
                <select name="jour">{% for j in jours %}<option value="{{ j }}">{{ j }}</option>{% endfor %}</select>
                <select name="creneau">{% for c in creneaux %}<option value="{{ c }}">{{ c }}</option>{% endfor %}</select>
                <input type="text" name="motif" placeholder="Motif de l'absence" required>
                <button type="submit" class="btn btn-orange">Signaler & RÃ©ajuster</button>
            </form>
        </div>
    </div>
    {% endif %}

    <!-- ==================== ESPACE Ã‰TUDIANT ==================== -->
    {% if role == 'etudiant' %}
    <div class="box" style="margin-top: 20px;">
        <h3>Rechercher une Salle Libre (Travaux de groupe / RÃ©visions)</h3>
        <form method="POST" action="/rechercher_salle" style="display: flex; gap: 10px; flex-wrap: wrap;">
            <select name="jour" style="width: 160px;">{% for j in jours %}<option value="{{ j }}">{{ j }}</option>{% endfor %}</select>
            <select name="creneau" style="width: 170px;">{% for c in creneaux %}<option value="{{ c }}">{{ c }}</option>{% endfor %}</select>
            <input type="number" name="capacite" value="4" placeholder="Nb Ã©tudiants" style="width: 140px;" required>
            <button type="submit" class="btn">Trouver une salle</button>
        </form>
        {% if salles_trouvees is not none %}
            <ul>
            {% for s in salles_trouvees %}
                <li><strong>{{ s.nom }}</strong> ({{ s.type }}) â€” CapacitÃ© : {{ s.capacite }} places</li>
            {% else %}
                <li>Aucune salle libre sur ce crÃ©neau.</li>
            {% endfor %}
            </ul>
        {% endif %}
    </div>
    {% endif %}

    <!-- ==================== EMPLOI DU TEMPS (COMMUN) ==================== -->
    <div class="box" style="margin-top: 20px;">
        <h3>Emploi du Temps (Temps RÃ©el)</h3>
        <table>
            <tr><th>Jour</th><th>CrÃ©neau</th><th>Type</th><th>MatiÃ¨re</th><th>Enseignant</th><th>Groupe</th><th>Salle</th></tr>
            {% for s in seances %}
            <tr>
                <td>{{ s.jour }}</td><td>{{ s.creneau }}</td><td>{{ s.type_seance }}</td>
                <td>{{ s.matiere_id }}</td><td>{{ s.enseignant_id }}</td><td>{{ s.groupe_id }}</td><td>{{ s.salle_id }}</td>
            </tr>
            {% endfor %}
        </table>
    </div>
</body>
</html>
"""

# --- UTILITAIRE SESSION ---
def get_current_user():
    if "email" not in session or "mdp" not in session:
        return None

    succes, message, user = auth_ctrl.se_connecter(
        session["email"],
        session["mdp"]
    )

    if not succes:
        print("Erreur authentification :", message)
        return None

    return user

# --- ROUTES ---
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

            print("LOGIN SUCCESS:", user.role)

            return redirect(url_for("dashboard"))

        error = message

    return render_template_string(LOGIN_HTML, error=error)

@app.route("/dashboard")
@app.route("/dashboard")
@app.route("/dashboard")
def dashboard():
    user = get_current_user()

    if not user:
        return redirect(url_for("login"))

    msg = request.args.get("msg")

    stats, demandes = None, []

    if user.role == "administrateur":
        admin_ctrl = AdminController(db)
        seances = db.find("seances", statut="confirmee")
        stats = admin_ctrl.statistiques_occupation()
        demandes = admin_ctrl.lister_demandes_reservation()

    elif user.role == "enseignant":
        seances = ProfController(db, user).consulter_emploi_du_temps()

    else:
        seances = EtudController(db, user).consulter_emploi_du_temps()

    return render_template_string(
        DASHBOARD_HTML,
        nom=user.nom_complet(),
        role=user.role,
        seances=seances,
        stats=stats,
        demandes=demandes,
        msg=msg,
        jours=JOURS_SEMAINE,
        creneaux=CRENEAUX_HORAIRES,
        salles_trouvees=None
    )

# --- ACTIONS ADMIN ---
@app.route("/admin/generer", methods=["POST"])
def admin_generer():
    user = get_current_user()
    if not user or user.role != "administrateur":
        return redirect(url_for("login"))
    res = AdminController(db).lancer_generation_edt(request.form.get("filiere_id"))
    return redirect(url_for("dashboard", msg=f"{res['creees']} sÃ©ance(s) gÃ©nÃ©rÃ©e(s) automatiquement."))

@app.route("/admin/ajouter_salle", methods=["POST"])
def admin_ajouter_salle():
    user = get_current_user()
    if not user or user.role != "administrateur":
        return redirect(url_for("login"))
    eq = [e.strip() for e in request.form.get("equipements", "").split(",") if e.strip()]
    AdminController(db).ajouter_salle(
        request.form.get("id"), request.form.get("nom"),
        request.form.get("type"), int(request.form.get("capacite")), eq
    )
    return redirect(url_for("dashboard", msg="Salle ajoutÃ©e avec succÃ¨s."))

@app.route("/admin/reservation/<res_id>/<decision>")
def admin_decision_res(res_id, decision):
    user = get_current_user()
    if not user or user.role != "administrateur":
        return redirect(url_for("login"))
    _, msg = AdminController(db).traiter_reservation(res_id, decision)
    return redirect(url_for("dashboard", msg=msg))

@app.route("/export/<fmt>")
def export_edt(fmt):
    seances = db.find("seances", statut="confirmee")
    if fmt == "pdf":
        chemin = export_service.exporter_pdf(seances)
    elif fmt == "excel":
        chemin = export_service.exporter_excel(seances)
    else:
        chemin = export_service.exporter_image(seances)
    return send_file(chemin, as_attachment=True)

# --- ACTIONS ENSEIGNANT & Ã‰TUDIANT ---

@app.route("/rechercher_salle", methods=["POST"])
def rechercher_salle():
    user = get_current_user()

    if not user:
        return redirect(url_for("login"))

    jour = request.form.get("jour")
    creneau = request.form.get("creneau")

    cap = int(request.form.get("capacite", 1))
    eq = [
        e.strip()
        for e in request.form.get("equipements", "").split(",")
        if e.strip()
    ]

    if user.role == "enseignant":
        ctrl = ProfController(db, user)
        salles = ctrl.rechercher_salle(jour, creneau, cap, eq)
        seances = ctrl.consulter_emploi_du_temps()

    elif user.role == "etudiant":
        ctrl = EtudController(db, user)
        salles = ctrl.rechercher_salle_revision(jour, creneau, cap)
        seances = ctrl.consulter_emploi_du_temps()

    else:
        return redirect(url_for(
            "dashboard",
            msg="La recherche de salles est rÃ©servÃ©e aux enseignants et aux Ã©tudiants."
        ))

    return render_template_string(
        DASHBOARD_HTML,
        nom=user.nom_complet(),
        role=user.role,
        seances=seances,
        stats=None,
        demandes=[],
        msg=None,
        jours=JOURS_SEMAINE,
        creneaux=CRENEAUX_HORAIRES,
        salles_trouvees=salles,
        jour_selectionne=jour,
        creneau_selectionne=creneau
    )



@app.route("/prof/reserver", methods=["POST"])
def prof_reserver():
    user = get_current_user()
    if not user or user.role != "enseignant":
        return redirect(url_for("login"))
    msg = ProfController(db, user).demander_reservation(
        request.form.get("groupe_id"), request.form.get("salle_id"),
        request.form.get("date"), request.form.get("creneau"), request.form.get("motif")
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

import threading
import webview

def start_server():
    app.run(host="127.0.0.1", port=5000, use_reloader=False)

if __name__ == "__main__":
    t = threading.Thread(target=start_server, daemon=True)
    t.start()
    webview.create_window("Emplois du Temps - UNIV", "http://127.0.0.1:5000", width=1280, height=800)
    webview.start()
