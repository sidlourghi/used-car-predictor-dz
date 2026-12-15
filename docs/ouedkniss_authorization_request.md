# Ouedkniss Data Access — Authorization Request (DRAFT, UNSENT)

**This has not been sent to anyone.** This is a template for the project owner to review,
fill in the bracketed placeholders, and send personally (e.g. through Ouedkniss's own contact
form, or whatever address they designate for business/legal inquiries — verify the right
channel on ouedkniss.com before sending; no address is assumed here). No automated tool sent
or will send this on your behalf.

Why this is needed: Ouedkniss's Terms of Service, Article 9, state that extracting or reusing
their content requires prior written authorization. This letter asks for that authorization,
or for an official data-access alternative, instead of scraping without permission.

---

## English version

Subject: Request for data-access authorization — academic research project

To the Ouedkniss team,

My name is [YOUR NAME], a computer science student in Algeria. I am building a non-commercial
portfolio project — a used-car price predictor for the Algerian market — as part of my
application to Master's programs in AI / Data Science in Italy.

Your Terms of Service (Article 9) reserve the right to authorize extraction and reuse of your
content. I am writing to request that authorization, or to ask whether an official API or
data-export option exists for academic/research use.

**What I would collect**, if authorized: only vehicle attributes already visible on public
listings — brand, model, year, mileage, fuel type, transmission, engine size, asking price,
wilaya, and listing date. I would **not** collect seller names, phone numbers, emails, WhatsApp
details, exact addresses, account IDs, personal profile information, or photographs.

**Scale and manner of collection**: a few thousand listings, collected once (or periodically,
if you prefer), with at least 3 seconds between requests, an honest identifying User-Agent, and
local caching so no page is downloaded twice. I'm glad to follow any additional constraints you
set (specific endpoints, rate limits, a required delay between collection runs, etc.).

**Purpose and sharing**: this data is used only to train a regression model and is not resold
or used commercially. I'm happy to share the resulting project, cite Ouedkniss as the data
source, and only publish aggregate statistics and code — not the raw listing data — unless you
explicitly permit redistribution.

I would appreciate a response confirming whether this use is authorized, and under what
conditions. Thank you for your time.

[YOUR NAME]
[YOUR EMAIL]
[DATE]

---

## Version française

Objet : Demande d'autorisation d'accès aux données — projet de recherche académique

À l'équipe Ouedkniss,

Je m'appelle [VOTRE NOM], étudiant en informatique en Algérie. Je développe un projet
personnel non commercial — un estimateur de prix de voitures d'occasion pour le marché
algérien — dans le cadre de ma candidature à des Masters en IA / Data Science en Italie.

Vos Conditions Générales d'Utilisation (Article 9) réservent le droit d'autoriser
l'extraction et la réutilisation de votre contenu. Je vous écris pour demander cette
autorisation, ou pour savoir s'il existe une API officielle ou un moyen d'export de données
à usage académique/recherche.

**Données concernées**, si autorisées : uniquement les caractéristiques déjà visibles sur les
annonces publiques — marque, modèle, année, kilométrage, carburant, boîte de vitesses,
cylindrée, prix demandé, wilaya et date de l'annonce. Je ne collecterais **aucune** donnée
personnelle : ni noms de vendeurs, ni numéros de téléphone, ni emails, ni coordonnées
WhatsApp, ni adresses exactes, ni identifiants de compte, ni photos.

**Échelle et méthode de collecte** : quelques milliers d'annonces, collectées une fois (ou
périodiquement, selon votre préférence), avec un délai d'au moins 3 secondes entre chaque
requête, un User-Agent identifiable honnête, et une mise en cache locale pour ne jamais
télécharger la même page deux fois. Je suis disposé à respecter toute contrainte
supplémentaire que vous souhaiteriez m'imposer.

**Finalité et partage** : ces données serviraient uniquement à entraîner un modèle de
régression, sans revente ni usage commercial. Je mentionnerai Ouedkniss comme source des
données et ne publierai que le code et des statistiques agrégées — pas les données brutes —
sauf autorisation explicite de votre part.

Je vous remercie par avance de votre réponse et reste à votre disposition pour toute
précision.

[VOTRE NOM]
[VOTRE EMAIL]
[DATE]

---

## If no response / if declined

Per `docs/data_sources.md`, the project continues on a licensed foreign reference dataset
(CarDekho, India) so the pipeline stays provable on real data while this request is pending.
A real Algerian dataset — from this authorization, or from a small hand-collected sample the
project owner decides to gather themselves — remains the goal before the project is called done
(see `CLAUDE.md` §12, Definition of Done).
