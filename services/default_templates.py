"""Textes par défaut : (objet, titre, corps, bouton). Modifiables dans l'interface.

Variables : {prenom} {jour} {duree} {jours_restants}
Les paragraphes sont séparés par une ligne vide.
"""

_CTA = "Découvrir KT Finance"

DEFAULT_TEMPLATES = {
    "welcome": (
        "Bienvenue parmi les testeurs de KT Finance",
        "Tes finances méritent plus de clarté.",
        "Merci de nous aider à construire KT Finance. Ton regard va vraiment compter.\n\n"
        "Pour commencer : ouvre le lien ci-dessous avec le compte Google qui a reçu cette invitation, "
        "accepte de participer au test, puis installe l'application depuis Google Play.\n\n"
        "Le test fermé dure {duree} jours. Merci de rester inscrit au programme pendant toute cette période.\n\n"
        "Quand c'est fait, réponds à ce message avec « Installé » pour que nous puissions le noter.",
        _CTA),
    "reminder_1": (
        "As-tu pu installer KT Finance ?",
        "Les premiers pas sont les plus simples.",
        "Nous voulions savoir si tout s'est bien passé pour rejoindre le test.\n\n"
        "Si ce n'est pas encore fait, le bouton ci-dessous te mène à la page d'inscription. "
        "Utilise bien l'adresse Google qui a reçu ce message.\n\n"
        "Un blocage ? Réponds-nous, une capture d'écran suffit pour que nous puissions t'aider.",
        _CTA),
    "reminder_2": (
        "Et si tu notais ta première dépense ?",
        "Une dépense notée, c'est déjà un repère.",
        "Quand tu as un moment, essaie d'ajouter un revenu et une dépense, comme dans ta vie réelle "
        "ou avec des montants fictifs.\n\n"
        "Est-ce que c'était rapide ? Est-ce qu'un mot ou un écran t'a fait hésiter ? "
        "C'est exactement ce que nous cherchons à savoir.",
        _CTA),
    "reminder_3": (
        "Pro ou famille : fais le tri avec KT Finance",
        "Chaque argent à sa place.",
        "KT Finance permet de séparer les finances de ton activité de celles de la maison.\n\n"
        "Peux-tu créer une opération dans chaque espace et nous dire si la différence est claire pour toi ?",
        _CTA),
    "reminder_4": (
        "Un objectif d'épargne en quelques minutes ?",
        "Donne une direction à ton épargne.",
        "Nous t'invitons à définir un objectif financier et à voir comment l'application "
        "t'accompagne dans la préparation de ton épargne.\n\n"
        "Qu'est-ce qui te serait le plus utile pour tenir cet objectif ? Ta réponse nous intéresse.",
        _CTA),
    "reminder_5": (
        "Ton avis sur les rapports KT Finance",
        "Tes chiffres doivent être faciles à lire.",
        "As-tu consulté les rapports financiers ? Dis-nous ce que tu comprends tout de suite "
        "et ce qui reste confus.\n\n"
        "Les critiques sont les bienvenues : un bug, une lenteur ou une idée, chaque retour nous aide.",
        _CTA),
    "reminder_6": (
        "Dernière ligne droite : ton retour compte",
        "Plus que quelques jours pour nous éclairer.",
        "Nous arrivons au jour {jour} sur {duree}. Si tu ne nous as pas encore écrit, "
        "trois questions suffisent :\n\n"
        "Qu'as-tu aimé ? Qu'est-ce qui t'a gêné ? Quelle fonction voudrais-tu voir ensuite ?\n\n"
        "Réponds simplement à ce message. Et merci de rester inscrit au test jusqu'à la fin.",
        _CTA),
    "thank_you": (
        "Merci d'avoir testé KT Finance",
        "Merci, vraiment.",
        "La période de {duree} jours de notre campagne se termine, et nous tenons à te remercier "
        "pour le temps que tu nous as accordé.\n\n"
        "Tes observations, grandes ou petites, nous aident à améliorer KT Finance. "
        "Si une dernière remarque te vient, tu peux toujours répondre à ce message.\n\n"
        "Cette campagne ne t'enverra plus de relances.",
        _CTA),
}
