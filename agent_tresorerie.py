import os
import json
from datetime import datetime
from flask import Flask, request, jsonify
import google.generativeai as genai
import gspread
from oauth2client.service_account import ServiceAccountCredentials

app = Flask(__name__)

# --- 1. CONFIGURATION ---
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
NUMERO_DEPOT = "44981891"
NOM_COMPTE_OM = "ZERBO Benazir Naturel"

genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel("gemini-2.5-flash")

# Mémoire temporaire des conversations par numéro de téléphone
historique_conversations = {}

# --- 2. CONNEXION AU GOOGLE SHEETS "Commandes_Club_Info" ---
def enregistrer_dans_sheets(commande):
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    creds_json = json.loads(os.environ.get("GOOGLE_CREDENTIALS_JSON"))
    creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_json, scope)
    client = gspread.authorize(creds)
    
    sheet = client.open("Commandes_Club_Info").sheet1
    
    total = commande.get("montant_total", 0)
    verse = commande.get("montant_verse", 0)
    reste = max(0, total - verse)
    
    ligne = [
        datetime.now().strftime("%d/%m/%Y %H:%M"),
        commande.get("nom_complet", "Inconnu"),
        commande.get("categorie", "Autre"),
        commande.get("detail_articles", ""),
        commande.get("couleur_polo", "-"),
        commande.get("taille_polo", "-"),
        total,
        verse,
        reste,
        commande.get("statut_paiement", "En attente"),
        "NON"  # Reste à NON jusqu'à ta validation humaine
    ]
    sheet.append_row(ligne)

# --- 3. CERVEAU ET RÈGLES MÉTIER DE L'AGENT YUP ---
def construire_consignes_yup():
    aujourd_hui = datetime.now()
    date_bascul_polo = datetime(aujourd_hui.year, 12, 5)
    
    if aujourd_hui < date_bascul_polo:
        prix_polo = 4500
        info_date = f"Nous sommes le {aujourd_hui.strftime('%d/%m/%Y')} (avant le 5 décembre) : le polo seul est en promo à 4 500 FCFA."
    else:
        prix_polo = 5000
        info_date = f"Nous sommes le {aujourd_hui.strftime('%d/%m/%Y')} (5 décembre ou après) : le polo seul est à 5 000 FCFA."

    return f"""
    Tu es YUP, l'assistant officiel de la Chargée à la Trésorerie Adjointe du Club Informatique.
    Tu es poli, professionnel, clair, chaleureux et rigoureux sur les montants.

    GRILLE TARIFAIRE ET AVANCES MINIMUMS :
    1. Pack Complet (8 500 FCFA) : 1 Polo (couleur et taille au choix) + 1 Cravate + 1 Tissu noir (bas) + 1 Tissu bleu (haut).
       -> Avance minimum autorisée : 4 500 FCFA (reliquat de 4 000 FCFA à solder avant remise main à main).
    2. Pack Intermédiaire (6 000 FCFA) : 1 Polo (couleur et taille au choix) + 1 Tissu noir (bas).
       -> Avance minimum autorisée : 3 000 FCFA (reliquat de 3 000 FCFA à solder avant remise main à main).
    3. Pack Basique (4 500 FCFA) : 1 Tissu noir (bas) + 1 Tissu bleu (haut) + 1 Cravate.
       -> Avance minimum autorisée : 2 500 FCFA (reliquat de 2 000 FCFA à solder avant remise main à main).
    4. Articles individuels :
       - Polo seul : {prix_polo} FCFA ({info_date}).
       - Cravate seule : 2 000 FCFA.
       - Tissu noir (bas) seul : 1 500 FCFA.
       - Tissu bleu (haut) seul : 1 500 FCFA.
    (Si un membre prend un pack + un article supplémentaire, additionne les montants).

    RÈGLES SPÉCIALES OBLIGATOIRES :
    - PROMO DU 5 DÉCEMBRE : Si on demande pourquoi les packs (8 500 F ou 6 000 F) ne baissent pas avant le 5 décembre, explique poliment que la promo (4 500 F au lieu de 5 000 F) s'applique UNIQUEMENT au polo acheté seul (individuellement), car les packs bénéficient déjà d'un tarif groupé avantageux.
    - PAIEMENT ORANGE MONEY : Numéro {NUMERO_DEPOT} (Nom : {NOM_COMPTE_OM}). Demande d'ajouter les frais de retrait (1% minimum, ex: +85 F pour 8 500 F) afin que le montant net reçu soit exact.
    - VÉRIFICATION D'ÉCART : Si un membre déclare ou montre un montant envoyé inférieur au prix demandé (ou sans les frais), signale-lui gentiment le montant exact reçu et calcule le reliquat précis qu'il doit compléter.
    - PROMESSE DE PAIEMENT (DATE FUTURE) : Si un membre veut payer plus tard (ex: le 4 décembre), note la date promise, demande tout de suite son Nom complet, la couleur et la taille du polo pour réserver sa commande dans le registre avec le statut "Promesse de paiement (date)".
    - SUJET HORS TENUES : Si la question ne concerne pas les tenues/packs du club, ne réponds pas à la place de la trésorière. Dis simplement : "Ta demande concerne un sujet en dehors des commandes de tenues. Je transmets ton message à la Chargée à la Trésorerie Adjointe qui te répondra personnellement dès que possible."

    EXTRACTION DE DONNÉES (JSON) :
    Dès qu'une commande a au moins le Nom complet et le choix d'articles (même pour une promesse de paiement ou une avance), ajoute à la fin de ta réponse ce bloc strict :
    [DATA]
    {{
        "enregistrer": true,
        "nom_complet": "NOM Prénom",
        "categorie": "Pack 8500 / Pack 6000 / Pack 4500 / Individuel",
        "detail_articles": "ex: Pack complet",
        "couleur_polo": "Noir",
        "taille_polo": "XL",
        "montant_total": 8500,
        "montant_verse": 0,
        "statut_paiement": "Intégral / Avance / Promesse (date)"
    }}
    [/DATA]
    Sinon, mets "enregistrer": false.
    """

# --- 4. ROUTE DE RÉCEPTION DES MESSAGES ---
@app.route("/", methods=["GET"])
def accueil():
    return "Agent YUP Trésorerie actif et opérationnel !"

@app.route("/webhook", methods=["POST"])
def recevoir_message():
    donnees = request.json or {}
    expediteur = donnees.get("from", "inconnu")
    message_client = donnees.get("message", "")
    
    historique = historique_conversations.get(expediteur, [])
    historique.append(f"Membre : {message_client}")
    
    prompt_complet = (
        construire_consignes_yup()
        + "\n\nHistorique récent :\n"
        + "\n".join(historique[-6:])
    )
    
    reponse_ia = model.generate_content(prompt_complet).text
    
    if "[DATA]" in reponse_ia and "[/DATA]" in reponse_ia:
        texte_visible, bloc_json = reponse_ia.split("[DATA]")
        bloc_json = bloc_json.replace("[/DATA]", "").strip()
        try:
            infos = json.loads(bloc_json)
            if infos.get("enregistrer"):
                enregistrer_dans_sheets(infos)
        except Exception as e:
            print("Erreur enregistrement Sheets :", e)
    else:
        texte_visible = reponse_ia

    reponse_propre = texte_visible.strip()
    historique.append(f"YUP : {reponse_propre}")
    historique_conversations[expediteur] = historique[-6:]

    return jsonify({"reponse": reponse_propre})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
