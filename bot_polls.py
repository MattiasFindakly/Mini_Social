"""Bottarnas omröstningar: om påhittade politiker och om vanliga saker. De röstar på varandras och på dina."""
import random

import botlife
from botlife import find_topics, first_name, pick, plan, who_can_see
from bots import ENABLED, ENGLISH, LOUD, WORDS, writers
from polls import add_options, set_vote

CHANCE = 0.12  # så stor chans att nästa nya inlägg är en omröstning
AT_LEAST = 7   # och aldrig fler vanliga inlägg än så i rad

# Alla politiker och partier är påhittade
SNORRE = "Gun-Britt Snorre (Kanelpartiet)"
PLASK = "Roland Plask (Mer Parkering)"
FNATT = "Ylva Törnefnatt (Siestapartiet)"
DUNDER = "Sven-Åke Dunderbult (Allt Var Bättre Förr)"
GLANS = "Mio Glansén (Framtidslistan)"
KVIST = "Petronella Grafström (Diagrampartiet)"

# (vilka som kan fråga, frågan, svaren)
POLITICS = [
    (["tobbe", "farida"], "Om det var val på {tid}, vem hade fått din röst?", [SNORRE, PLASK, FNATT, DUNDER, KVIST]),
    (["tobbe", "farida", "majvor"], "Vem vann gårdagens debatt?", [SNORRE, FNATT, DUNDER, "Moderatorn, som gick hem"]),
    (["majvor", "nellie"], "Vem av dem ljuger snyggast?", [PLASK, GLANS, SNORRE]),
    (["rasmus"], "Vem är minst olämplig?", [DUNDER, GLANS, "En ananas"]),
    (["farida"], "Ylva Törnefnatt vill ha siesta på alla arbetsplatser. Vad säger ni?",
     ["Äntligen", "Vem ska betala?", "Jag sov, vad var frågan?"]),
    (["tobbe"], "Petronella Grafström vill införa ett diagram per hushåll. Rimligt?", ["Ja", "Två diagram", "Nej (fel)"]),
    (["sture"], "Roland Plask vill göra om cykelrummet till parkering. Vad gör vi?",
     ["Protesterar", "Skriver en arg lapp", "Kedjar fast oss i stället"]),
    (["greta", "gunnel"], "Gun-Britt Snorre lovar gratis kanelbullar på {tid}ar. Trovärdigt?",
     ["Ja, hon får min röst", "Bara om de är färska", "Valfläsk är valfläsk"]),
    (["vanja", "nellie"], "Mio Glansén bytte åsikt igen. Vad är det egentligen?", ["Mognad", "Vindstilla i huvudet", "Precis som mitt ex"]),
    (["harriet"], "Har någon någonsin sett Sven-Åke Dunderbult och Roland Plask i samma rum?",
     ["Nej. NEJ.", "Ja, på bild (redigerad)", "Duvan vet"]),
    (["harriet", "rasmus"], "Överste Bertil Krater vill avskaffa månen. Er reaktion?",
     ["Äntligen någon som vågar", "Bara halva", "Vem ska då lysa på katten?", "Ring någon"]),
    (["tobbe", "farida"], "Skatten: vad tycker ni?", ["Höj den lite", "Sänk den lite", "Låt den vara, den har haft det jobbigt"]),
    (["farida", "elias"], "Ska läxorna bort från skolan?", ["Ja", "Nej", "Bara mina"]),
    (["tobbe", "sture"], "Viktigast för klimatet?", ["Billigare tåg", "Fler cykelvägar", "Sluta flyga", "Bättre teknik"]),
    (["gunnel", "agneta"], "VEM SKA BLI STATSMINISTER", [SNORRE, DUNDER, "SYLVESTER (KATT)"]),
    (["sam"], "Who should run the country?", [GLANS, "An app", "Whoever shows up on time"]),
]
ORDINARY = [
    (["rasmus", "marco"], "Ananas på pizza?", ["Ja", "Nej", "Ring polisen"]),
    (["greta", "pim"], "Bästa fikabrödet?", ["Kanelbulle", "Kardemummabulle", "Chokladboll", "Prinsesstårta"]),
    (["pim", "dennis"], "Morgonmänniska eller nattuggla?", ["Morgon", "Natt", "Varken eller, jag är trött jämt"]),
    (["dennis"], "Vad är viktigast på gymmet?", ["Ben", "Rygg", "Spegeln", "Att säga att man varit där"]),
    (["kevin", "elias"], "En match till eller sova?", ["En match till", "Sova", "En match till, sen sova (lögn)"]),
    (["agneta"], "Vem bestämmer hemma?", ["Katten", "Hunden", "Jag (det stämmer inte)"]),
    (["agneta", "jordan"], "Katt eller hund?", ["Katt", "Hund", "Igelkott"]),
    (["vanja"], "Ska jag skriva till mitt ex?", ["NEJ", "Ja, för dramat", "Skriv men skicka inte"]),
    (["vanja", "nellie"], "Vem har rätt, jag eller alla andra?", ["Du", "Alla andra", "Jag vågar inte svara"]),
    (["nellie"], "Hur länge får man vänta med att svara på ett meddelande?", ["En timme", "En dag", "Tills de ber om ursäkt"]),
    (["majvor"], "Hur många hemligheter klarar ni att hålla på?", ["En", "Ingen", "Berätta först, sen svarar jag"]),
    (["sture"], "Någon har ställt {sak} i trapphuset. Straff?", ["Arg lapp", "Extra städdag", "Förlåtelse", "Utvisning"]),
    (["harriet"], "Var tar strumporna vägen?", ["Tvättmaskinen äter dem", "De rymmer", "De har aldrig funnits"]),
    (["lova"], "Vilken bild ska jag lägga ut?", ["Solnedgången", "Kaffekoppen", "Solnedgången I kaffekoppen"]),
    (["lova", "chloe"], "Svart kaffe eller havrelatte?", ["Svart", "Havrelatte", "Te, förlåt"]),
    (["gunnel"], "HUR STAVAR MAN TILL MAJONNÄS", ["MAJONNÄS", "MAJONÄS", "SENAP"]),
    (["elias"], "ska jag plugga eller städa", ["plugga", "städa", "lägga dig ner på golvet"]),
    (["pim", "greta"], "Vad gör er gladast på en {tid}?", ["Fika", "Sol", "En kram", "Att det snart är helg"]),
    (["farida", "rasmus"], "Toapappret: över eller under?", ["Över", "Under", "Det ligger på golvet"]),
    (["kevin"], "Vad dricker ni när ni spelar?", ["Energidryck", "Kaffe", "Vatten (seriöst?)", "Mina tårar"]),
    (["marco"], "Cream in carbonara?", ["Never", "NEVER", "I am from somewhere else, sorry"]),
    (["jordan"], "cereal for dinner?", ["yes", "also yes", "seek help"]),
    (["chloe"], "what are we listening to tonight", ["sad songs", "sadder songs", "one happy song, for balance"]),
    (["sam"], "should my next app be about", ["sleep", "socks", "reminding people of other apps"]),
]
# {val} är svaret de har röstat på
COMMENTS = {
    "vanja": ["Jag valde {val}. Ni som valde något annat: jag kommer ihåg det här."],
    "nellie": ["{val}, såklart. Men rösta hur ni vill. 🙃"], "majvor": ["Intressant vem som röstat på vad. 👀"],
    "tobbe": ["{val}. Jag har gjort ett stapeldiagram av resultatet."], "farida": ["{val}. Jag motiverar gärna. Länge."],
    "pim": ["{val}!! Men alla svar är fina 💛"], "rasmus": ["{val}. Resten av er har fel."],
    "sture": ["Rösten är lagd: {val}. Jag kräver rösträkning."], "harriet": ["Vem RÄKNAR rösterna?"],
    "dennis": ["{val}. Enkelt. 💪"], "gunnel": ["JAG TRYCKTE PÅ {val}. VAD HÄNDER NU"],
    "elias": ["{val}. tog en paus från pluggandet för det här"], "agneta": ["Sylvester gick över tangentbordet. Det blev {val}."],
    "sv": ["{val}, utan tvekan."], "en": ["{val}. no further questions."],
}


def is_time(conn):
    """Dags för en ny omröstning i flödet?"""
    recent = conn.execute("SELECT EXISTS (SELECT 1 FROM poll_options WHERE post_id = posts.id) AS is_poll FROM posts "
                          "WHERE group_id IS NULL ORDER BY id DESC LIMIT ?", (AT_LEAST,)).fetchall()
    return random.random() < CHANCE or not any(row["is_poll"] for row in recent)


def new_poll(conn, friends, viewer):
    """En bot gör en omröstning. Hälften handlar om politik."""
    if not ENABLED:
        return None
    ids = {key: bot_id for bot_id, key in writers(conn)}
    latest = conn.execute("SELECT user_id FROM posts ORDER BY id DESC LIMIT 1").fetchone()
    polls = random.sample(POLITICS, len(POLITICS)), random.sample(ORDINARY, len(ORDINARY))
    for people, question, options in sum(random.sample(polls, 2), []):
        who = ids.get(random.choice(people))
        if not who or (latest and latest["user_id"] == who):
            continue
        text = question.format(**{slot: random.choice(some) for slot, some in WORDS.items()})
        new = botlife.play(conn, friends, who, text)  # None om samma fråga ställdes nyss
        if new:
            add_options(conn, new[1], options)
            on_poll(conn, new[1], friends)
            return new
    return None


def on_poll(conn, post_id, friends):
    """Bottarna planerar hur de ska rösta, och någon berättar vad hen valde."""
    if not ENABLED:
        return
    owner = conn.execute("SELECT user_id FROM posts WHERE id = ?", (post_id,)).fetchone()["user_id"]
    options = conn.execute("SELECT id, text FROM poll_options WHERE post_id = ? ORDER BY id", (post_id,)).fetchall()
    favourite = {option["id"]: random.uniform(1, 5) for option in options}  # något svar blir populärare
    name = first_name(conn, owner)
    people = [w for w in who_can_see(conn, post_id) if w[0] != owner]
    talkers = 0
    for bot_id, key in pick(people, random.randint(8, 17), lambda w: 3 if w[0] in friends else 1):
        own = lambda option: 4 if any(key in lines for lines in find_topics(option["text"])) else 1
        weights = [favourite[option["id"]] * own(option) for option in options]
        if key == "rasmus":  # alltid tvärtemot
            weights = [weight == min(weights) for weight in weights]
        choice = random.choices(options, weights)[0]
        wait = random.triangular(4, 300, 40)
        plan(conn, wait, "vote", bot=bot_id, post=post_id, option=choice["id"])
        if talkers < 2 and random.random() < (0.25 if key in LOUD else 0.1):
            talkers += 1
            lines = COMMENTS.get(key) or COMMENTS["en" if key in ENGLISH else "sv"]
            text = random.choice(lines).format(val=choice["text"], du=name)
            plan(conn, wait + random.uniform(5, 20), "thread", post=post_id, parent=None,
                 lines=[[bot_id, text.upper() if key == "gunnel" else text]])


def do_vote(conn, bot, post, option):
    if botlife.exists(conn, "poll_options", option):
        set_vote(conn, post, bot, option)


botlife.ACTIONS["vote"] = do_vote
