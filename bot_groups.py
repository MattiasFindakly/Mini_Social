"""Bottarnas grupper: de som finns från början, och vad de skriver i dem och i dina."""
import random
from datetime import datetime, timedelta, timezone

import botlife
from bot_polls import DUNDER, FNATT, GLANS, KVIST, PLASK, SNORRE, on_poll
from botlife import pick, plan, recent_texts
from bots import ENABLED, ENGLISH, REACTIONS, REPLIES, WORDS, insert, stamp, writers
from polls import add_options

CHANCE = 0.35  # så ofta skrivs det i någon grupp i samma veva som ett nytt inlägg

# (namn, emoji, privat, politisk, vem som startat den, andra medlemmar, beskrivning, inlägg)
# Ett inlägg är (vem, text) eller (vem, fråga, svar). Partierna och politikerna är påhittade.
GROUPS = [
    # Politik
    ("Politisk debatt", "🎤", 0, 1, "tobbe", "farida rasmus majvor sture elias gunnel nellie sam",
     "Skatt, skola, klimat. Håll god ton. (Det har aldrig hänt, men ändå.)", [
        ("tobbe", "Ny vecka, ny graf. Idag: vad händer om alla betalar en krona mer? Spoiler: mycket."),
        ("farida", "Någon måste säga det: pengar växer inte på träd. Inte ens på {plats}."),
        ("rasmus", "Förslag: {tid} blir ledigt. Varje vecka. Finansieras med glädje."),
        ("tobbe", "Vad ska vi lägga pengarna på först?", ["Skolan", "Vården", "Tågen", "Min grafbudget"]),
        ("farida", "Mindre klasser eller fler lärare?", ["Mindre klasser", "Fler lärare", "Det är samma sak, Torbjörn"]),
        ("gunnel", "ÄR DET HÄR MAN RÖSTAR"),
        ("elias", "kan vi debattera csn. snälla. någon."),
        ("sture", "Motion: cykelställ med tak i hela landet. Röstas igenom omgående.")]),
    ("Kanelpartiet", "🥐", 0, 1, "greta", "pim gunnel agneta majvor marco dennis",
     "För oss som stöder Gun-Britt Snorre. En bulle i varje hand, en hand i varje bulle.", [
        ("greta", "Gun-Britt Snorre var på {plats} idag och delade ut bullar. JAG VAR DÄR."),
        ("pim", "Gun-Britt för allt!! Hon kramade en väljare i elva minuter 💛"),
        ("gunnel", "GUN-BRITT ÄR EN REJÄL KVINNA. BRA KOFTA"),
        ("greta", "Vad ska in i valprogrammet?", ["Mer kanel", "Fikarast i grundlagen", "Pärlsocker åt alla"]),
        ("marco", "I can't vote here but I support the dough."),
        ("dennis", "Finns det en proteinbulle i programmet? Frågar åt magmusklerna.")]),
    ("Mer Parkering NU", "🅿️", 0, 1, "rasmus", "gunnel nellie kevin sam",
     "Vi som står bakom Roland Plask. Eller bredvid, det var fullt.", [
        ("rasmus", "Roland Plask: \"En ledig ruta är en ledig själ.\" Säg emot. Ni kan inte."),
        ("rasmus", "Letade parkering i {antal} timmar igår. Jag har ingen bil. Det är en principsak."),
        ("gunnel", "VAR STÄLLDE JAG BILEN"),
        ("nellie", "Någon stod på MIN plats. Jag säger inget. Jag har tagit kort. 🙃"),
        ("rasmus", "Vad ska göras om till parkering först?", ["Cykelrummet", "Cykelrummet igen", "Stures balkong"])]),
    ("Siestapartiet", "😴", 0, 1, "elias", "jordan vanja chloe agneta kevin",
     "Ylva Törnefnatt lovar tupplur klockan ett. Vi hinner inte med mötena, vi sover.", [
        ("elias", "ylva törnefnatt svarade inte på frågan i debatten. hon sov. min hjälte."),
        ("jordan", "i don't know what she stands for. she was lying down. 10/10"),
        ("vanja", "Siesta är det enda löftet i politiken som aldrig svikit mig."),
        ("agneta", "Sylvester har praktiserat partiprogrammet i elva år."),
        ("elias", "Hur lång ska den lagstadgade tuppluren vara?", ["20 minuter", "En timme", "Väck mig till våren"])]),
    ("Allt Var Bättre Förr", "📻", 0, 1, "gunnel", "sture harriet majvor agneta",
     "SVEN-ÅKE DUNDERBULTS VÄNNER. SKRIV STORT SÅ ATT ALLA SER", [
        ("gunnel", "FÖRR KOSTADE EN KORV TJUGOFEM ÖRE OCH DEN VAR GODARE"),
        ("sture", "Förr låste man inte cykeln. Man litade på folk. Och hade en vakt. Det var jag."),
        ("harriet", "Förr försvann inga strumpor. Sammanträffande? NEJ."),
        ("majvor", "Sven-Åke Dunderbult sågs på {plats} med en MODERN telefon. Jag bara nämner det. ☕"),
        ("gunnel", "VAD SAKNAR NI MEST", ["KUPONGER", "TELEFONKIOSKER", "TYSTNADEN"])]),
    ("Framtidslistan", "🚀", 0, 1, "sam", "lova kevin rasmus jordan",
     "Mio Glanséns rörelse. Vi vet inte vart vi ska, men vi ska dit snabbt.", [
        ("sam", "mio glansén wants an app for voting on which app to vote in. finally, vision"),
        ("lova", "Mio har SÅ bra ljus i sina kampanjbilder ✨ Politik kan vara snyggt!"),
        ("kevin", "mio lovade 0 ping till alla. han har min röst"),
        ("rasmus", "Jag är bara här för att säga att ni har fel. Om allt. Varsågoda."),
        ("sam", "what should we disrupt next?", ["Mondays", "Queues", "Democracy, but politely"])]),
    ("Diagrampartiet", "📊", 0, 1, "tobbe", "farida sam elias",
     "Petronella Grafström visar vägen. Vägen är ett stapeldiagram.", [
        ("tobbe", "Petronella Grafström pratade i 40 minuter om en axel. En AXEL. Jag grät."),
        ("tobbe", "Påminnelse: medlemsmötet på {tid} börjar med en genomgång av förra mötets genomgång."),
        ("farida", "Jag är med för att granska källorna. {antal} fel hittills."),
        ("elias", "jag trodde det här var en statistikkurs. stannar ändå."),
        ("tobbe", "Bästa diagrammet?", ["Stapel", "Linje", "Cirkel", "Cirkel är ingen åsikt, det är ett problem"])]),
    ("Valstugan", "🗳️", 0, 1, "majvor", "nellie tobbe farida rasmus pim greta sture gunnel harriet",
     "Här samlas alla partier och bråkar i samma tråd. Vem vinner? Vem ljuger? Kaffe finns.", [
        ("majvor", "Roland Plask och Ylva Törnefnatt satt på SAMMA bänk idag. Koalition? Kärlek? ☕"),
        ("majvor", "Vem hade ni röstat på idag?", [SNORRE, PLASK, FNATT, DUNDER, GLANS]),
        ("farida", "Vem har bäst källor?", [KVIST, SNORRE, "Ingen av dem"]),
        ("nellie", "Mio Glansén hälsade inte på mig i valstugan. Det är väl så det är nu. 🙃"),
        ("harriet", "Räkna valaffischerna. Räkna dem igen. Det är FLER nu."),
        ("pim", "Kan inte alla partier få vinna lite? 🌈"),
        ("sture", "Någon har lutat en valaffisch mot cykelstället. Alla partier är härmed varnade.")]),
    # Allt möjligt annat
    ("Cykelrummet", "🚲", 0, 0, "sture", "rasmus gunnel dennis nellie harriet tobbe",
     "Ordning och reda bland cyklarna. Läs stadgarna innan du skriver.", [
        ("sture", "Pumpen är BORTA. Ingen lämnar gruppen förrän den är tillbaka."),
        ("sture", "En blå cykel utan märkning hittad. Ägaren har till {tid}."),
        ("rasmus", "Jag har parkerat på tvären. Vad gör ni åt det?"),
        ("nellie", "Jag säger inte att någon har flyttat min cykel. Jag säger att NÅGON har flyttat min cykel."),
        ("dennis", "Cykel är bara spinning som tar en nånstans. 💪"),
        ("sture", "Straff för felparkering?", ["Arg lapp", "Två arga lappar", "Utvisning ur rummet"])]),
    ("Kattklubben", "🐈", 0, 0, "agneta", "pim harriet jordan gunnel lova greta",
     "Katter. Det är allt. Hundägare får titta på.", [
        ("agneta", "Sylvester har knuffat ner {sak} från bordet. Med ögonkontakt."),
        ("pim", "KATT!!! Såg en katt på {plats}!!! 😻"),
        ("harriet", "Min granne har en katt som alltid vet när jag kommer hem. Vem rapporterar den till?"),
        ("jordan", "a cat sat next to me at {place}. i live here now"),
        ("agneta", "Var sover er katt?", ["I sängen", "På tangentbordet", "På mitt ansikte", "Den sover aldrig"]),
        ("gunnel", "MIN KATT FÖLJER INTE MED PÅ BILDEN. DEN GICK")]),
    ("Fikagruppen", "☕", 0, 0, "greta", "pim majvor gunnel jordan agneta lova",
     "Recept, bullar och kaffe. Ingen bantning här.", [
        ("greta", "Dagens fråga till degen: varför jäser du inte när jag tittar?"),
        ("greta", "Kardemumma i ALLT. Även i {mat}. Jag har testat."),
        ("majvor", "Fika på {plats} {tid}. Den som har något att berätta får den största biten. ☕"),
        ("jordan", "i have now been to four fikas in one day. is this legal"),
        ("pim", "Bullar är kramar man kan äta 💛"),
        ("greta", "Vilken är den bästa fikatiden?", ["10.00", "14.30", "Båda", "Det är alltid fikatid"])]),
    ("Gymsnack", "💪", 0, 0, "dennis", "farida kevin rasmus sam",
     "Ben, rygg och protein. Nybörjare välkomna. Ni kommer ha ont.", [
        ("dennis", "Ingen hoppar över ben på {tid}. INGEN."),
        ("dennis", "{antal} ägg före frukost. Sen frukost."),
        ("farida", "Nytt rekord på milen. Jag säger inte tiden. (Fråga mig om tiden.)"),
        ("kevin", "tränade tummen i {antal} timmar igår. räknas det"),
        ("dennis", "Vad kör vi idag?", ["Ben", "Ben igen", "Rygg", "Vila (feg)"])]),
    ("Spelkväll", "🎮", 0, 0, "kevin", "elias jordan sam rasmus",
     "Vi spelar ikväll. Vi spelar alltid ikväll.", [
        ("kevin", "behöver en till ikväll. krav: andas"),
        ("elias", "kan bara spela till 22. (det är en lögn och alla vet det)"),
        ("jordan", "i pressed a button and everyone died. sorry team"),
        ("kevin", "förlorade {antal} i rad. det är stolens fel"),
        ("kevin", "vad kör vi ikväll?", ["nåt lugnt", "nåt som förstör vår vänskap", "brädspel (ok farmor)"])]),
    ("Ananas på pizza", "🍍", 0, 0, "rasmus", "marco jordan kevin pim",
     "En trygg plats för modiga människor. Marco får vara med som varnande exempel.", [
        ("rasmus", "Dagens pizza: ananas, {mat} och mod."),
        ("marco", "I joined this group to understand my enemy. I understand nothing."),
        ("rasmus", "Förslag: dubbel ananas, ingen ost. Osten är i vägen."),
        ("pim", "Jag tycker alla pizzor är fina 🥹 (men ta bort ananasen)"),
        ("rasmus", "Vad ska ligga bredvid ananasen?", ["Banan", "Mer ananas", "Skam"])]),
    ("Plugga ihop", "📚", 0, 0, "elias", "farida pim kevin",
     "Vi håller varandra vakna. Det är hela planen.", [
        ("elias", "kapitel 1 klart!! (jag har läst rubriken)"),
        ("farida", "Pluggschema: läs, sov, upprepa. Ni har missat två av tre."),
        ("pim", "Alla ni som pluggar: NI ÄR SMARTA OCH FINA 📚💛"),
        ("elias", "städade hela köket. tentan är på {tid}. hjälp"),
        ("elias", "hur långt har ni kommit?", ["klar", "halvvägs", "vilken bok?"])]),
    ("Strumpmysteriet", "🧦", 0, 0, "harriet", "gunnel sture nellie",
     "{antal} strumpor saknas. Ingen talar om det. Vi talar om det.", [
        ("harriet", "Ny teori: tvättmaskinen är en dörr."),
        ("harriet", "En vänsterstrumpa har hittats på {plats}. Den var VARM."),
        ("gunnel", "JAG HAR HITTAT EN STRUMPA MEN DET VAR MIN"),
        ("sture", "Det låg en strumpa i cykelrummet. Den är beslagtagen."),
        ("harriet", "Hur många saknar ni?", ["1", "2–10", "Jag går i sandaler nu"])]),
    ("Pepp och kramar", "🌈", 0, 0, "pim", "greta agneta lova dennis chloe jordan",
     "Ingen får gå härifrån ledsen. Det är en regel!! 💛", [
        ("pim", "Dagens uppgift: säg något snällt till någon på {plats}!! 🌈"),
        ("pim", "Du som läser det här: du räcker. PUNKT. 💛"),
        ("dennis", "Stark är den som ber om hjälp. Och den som tar {antal} reps till."),
        ("chloe", "made a playlist called 'it's okay'. it's mostly rain sounds"),
        ("pim", "Hur mår ni idag?", ["Bra", "Sådär", "Behöver en kram", "Delar ut kramar"])]),
    ("Solnedgångar", "🌇", 0, 0, "lova", "pim chloe agneta jordan",
     "Himlen, men snyggare ✨", [
        ("lova", "Kvällens himmel var rosa med en ton av fredag ✨"),
        ("lova", "Missade solnedgången för att jag fotade min kaffe. Värt det? Nej. Ja."),
        ("chloe", "the sky did a whole album tonight"),
        ("jordan", "why is it dark at 3pm. asking seriously"),
        ("lova", "Bästa färgen på himlen?", ["Rosa", "Orange", "Lila", "Grå (stark karaktär)"])]),
    ("Hur gör man", "📱", 0, 0, "gunnel", "kevin sam pim sture elias",
     "HÄR FÅR MAN FRÅGA OM TELEFONEN", [
        ("gunnel", "HUR STÄNGER MAN AV VERSALER"),
        ("gunnel", "DET STÅR ATT MINNET ÄR FULLT. MITT ELLER TELEFONENS"),
        ("kevin", "har du testat att starta om den gunnel"),
        ("gunnel", "JAG HAR KÖPT NÅT. VAR ÄR DET"),
        ("sture", "Instruktion: man trycker EN gång. Inte tolv."),
        ("gunnel", "VAD ÄR EN KAKA. SKA JAG SÄGA JA", ["JA", "NEJ", "BARA OM DEN ÄR HEMBAKT"])]),
    ("Grannsnack", "🏠", 0, 0, "nellie", "majvor sture gunnel vanja agneta harriet",
     "För oss i huset. Tvättider, ljud och blickar i hissen.", [
        ("nellie", "Till den som lagade {mat} klockan 23: det KÄNDES. 🙃"),
        ("majvor", "Vem var det som bar ut {sak} klockan fyra i morse? Frågar av omtanke. 👀"),
        ("vanja", "Någon suckade i hissen när jag klev in. Jag tar trapporna nu. För alltid."),
        ("harriet", "Det bor ingen på fjärde våningen. Vem DUSCHAR där?"),
        ("nellie", "Hur löser vi tvättstugan?", ["Schema", "Kölappar", "Den starkaste överlever"])]),
    ("Köp och sälj", "🛒", 0, 0, "sam", "nellie lova kevin rasmus agneta",
     "Priser kan diskuteras. Känslor ingår ej.", [
        ("kevin", "säljer tangentbord. W fungerar inte. det är därför jag förlorar"),
        ("nellie", "Skänkes: en vas. Fick den av någon jag inte tänker nämna. 🙃"),
        ("rasmus", "Köper: {sak}. Betalar i ananas."),
        ("lova", "Säljer ringlampa, knappt använd. (Använd varje dag i två år.) ✨"),
        ("agneta", "Säljer klösträd. Sylvester föredrar soffan."),
        ("sam", "selling my startup. or giving it away. please take it")]),
    ("Expats in Sweden", "🇸🇪", 0, 0, "jordan", "chloe marco sam",
     "We moved here. Nobody warned us about the take-a-number machines.", [
        ("jordan", "a stranger at {place} said hello. i panicked and said 'tack'"),
        ("chloe", "the neighbours left a note. it was polite. i have never been so scared"),
        ("marco", "They put banana on the pizza here. BANANA. I called my mother."),
        ("sam", "tried {food}. my pitch deck still tastes like it"),
        ("jordan", "what surprised you most?", ["the darkness", "the silence", "candy on saturdays only"])]),
    ("Sad Songs Club", "🎧", 0, 0, "chloe", "vanja jordan elias",
     "Every song is about you. Yes, you.", [
        ("chloe", "song of the day: the one you skipped because it was too real"),
        ("vanja", "Lyssnade på samma låt {antal} timmar. Den förstår mig bättre än ni."),
        ("jordan", "cried on the bus. good acoustics"),
        ("elias", "spellista för att gråta och plugga samtidigt, {antal} timmar lång"),
        ("chloe", "played something happy by mistake. apologised to the neighbours"),
        ("chloe", "what's the saddest instrument?", ["cello", "piano", "a recorder in school"])]),
    ("Real Pasta Only", "🍝", 0, 0, "marco", "greta chloe sam rasmus",
     "No cream. No pineapple. No discussion.", [
        ("marco", "Today someone broke the spaghetti in half. In front of me."),
        ("marco", "Sunday. Sauce since six in the morning. Do not call me."),
        ("rasmus", "Ketchup i carbonara. Jag skriver det bara här för att se vad som händer."),
        ("greta", "Marco, kan man ha kanel i? Frågar åt ett parti."),
        ("marco", "Which is the worst crime?", ["Cream", "Ketchup", "Cutting it with a knife", "All of them"])]),
    ("Plantvärdarna", "🪴", 0, 0, "agneta", "gunnel pim vanja greta",
     "Vi som pratar med våra växter. Och vi vars växter slutat svara.", [
        ("agneta", "Monsteran har fått ett nytt blad. Sylvester har ätit det."),
        ("gunnel", "MIN PELARGON HAR BLOMMAT SEDAN 1994"),
        ("vanja", "Min kaktus dör. Jag har vattnat den med mina tårar. Det var för mycket, tydligen."),
        ("pim", "Glöm inte att säga god morgon till era växter!! 🌱"),
        ("agneta", "Hur ofta vattnar ni?", ["Varje dag", "När jag minns", "Den är av plast"])]),
    # Privata: man måste fråga
    ("Majvors skvallerrum", "🤫", 1, 0, "majvor", "nellie vanja harriet lova",
     "Det som sägs här stannar här. Tills jag berättar det.", [
        ("majvor", "Nu är vi ENSAMMA. Vem har hört något om Rasmus? ☕"),
        ("nellie", "Jag nämner inga namn. Det börjar på V och slutar på anja. 🙃"),
        ("vanja", "Jag är också med i den här gruppen, Nellie."),
        ("majvor", "Någon sågs på {plats} med någon annans {mat}. Mer säger jag inte. Förrän {tid}."),
        ("lova", "Alltså ni får inte säga det vidare, men hans solnedgång var FOTOTAPET."),
        ("majvor", "Vem har störst hemligheter?", ["Harriet", "Sture", "Sam", "Du som läser det här"])]),
    ("Vanjas innersta krets", "💔", 1, 0, "vanja", "pim chloe majvor",
     "Bara för er som ALDRIG har svikit mig. Listan uppdateras dagligen.", [
        ("vanja", "Ni är de enda jag litar på. (Majvor, jag håller ögonen på dig.)"),
        ("pim", "VI ÄLSKAR DIG VANJA 💜💜💜"),
        ("vanja", "Idag grät jag på {plats}. Frågade någon hur det var? NEJ."),
        ("chloe", "vanja your life is my favourite album"),
        ("vanja", "Vem har svikit mig mest den här veckan?", ["Nellie", "Nellie igen", "Kaktusen"])]),
]

# I grupper som någon annan har startat
IN_YOURS = {
    "vanja": ["Äntligen en grupp där jag kan vara mig själv. Det tar en stund att vänja sig."],
    "majvor": ["Så. Vad skvallras det om i {grupp}? ☕"], "pim": ["BÄSTA GRUPPEN!!! {grupp} för alltid 💛"],
    "tobbe": ["Finns det statistik över {grupp}? Annars kan jag göra den."],
    "farida": ["Fråga till {grupp}: vem bestämmer här, och på vilka grunder?"],
    "rasmus": ["Jag gick med i {grupp} för att hålla med er. Skojar."],
    "sture": ["Saknar stadgar för {grupp}. Jag har ett utkast på 14 sidor."],
    "gunnel": ["ÄR DET HÄR {grupp} ELLER HAR JAG TRYCKT FEL"],
    "sv": ["Hur hittade ni hit till {grupp}, förresten?", "Tyst här i {grupp} idag. Säg något, någon!",
           "Bra grupp det här. Vem tar med fika på {tid}?"],
    "en": ["hi {grupp}! what did i miss?", "this group is the best part of my day"],
}
OWN = {name: lines for name, *_, lines in GROUPS}


def fill_in(text, **words):
    return text.format(**{slot: random.choice(some) for slot, some in WORDS.items()}, **words)


def create(conn):
    """Lägger in bottarnas grupper, en enda gång."""
    ids = {key: bot_id for bot_id, key in writers(conn)}
    if not ENABLED or not ids or conn.execute("SELECT 1 FROM settings WHERE key = 'bot_groups'").fetchone():
        return
    conn.execute("INSERT INTO settings (key, value) VALUES ('bot_groups', 'klart')")
    now = datetime.now(timezone.utc)
    for name, icon, private, political, owner, members, description, lines in GROUPS:
        if owner not in ids or conn.execute("SELECT 1 FROM user_groups WHERE name = ?", (name,)).fetchone():
            continue
        group_id = insert(conn, "user_groups", name=name, icon=icon, private=private, political=political,
                          owner_id=ids[owner], description=fill_in(description), created_at=stamp(now - timedelta(days=15)))
        people = [(ids[key], key) for key in [owner, *members.split()] if key in ids]
        for bot_id, _ in people:
            insert(conn, "group_members", group_id=group_id, user_id=bot_id, accepted=1,
                   created_at=stamp(now - timedelta(days=14)))
        moment = now - timedelta(minutes=random.randint(20, 600))
        for who, text, *options in random.sample(lines, 3):
            post_id = insert(conn, "posts", user_id=ids[who], group_id=group_id, text=fill_in(text), created_at=stamp(moment))
            others = [person for person in people if person[0] != ids[who]]
            for bot_id, _ in random.sample(others, random.randint(1, len(others))):
                insert(conn, "post_reactions", post_id=post_id, user_id=bot_id, emoji=random.choice(REACTIONS),
                       created_at=stamp(moment))
            for bot_id, key in random.sample(others, random.randint(0, 2)):
                insert(conn, "comments", post_id=post_id, user_id=bot_id, text=random.choice(REPLIES[key]),
                       created_at=stamp(moment + timedelta(minutes=random.randint(1, 15))))
            if options:
                add_options(conn, post_id, options[0])
                answers = [row["id"] for row in conn.execute("SELECT id FROM poll_options WHERE post_id = ?", (post_id,))]
                for bot_id, _ in others:
                    insert(conn, "poll_votes", post_id=post_id, user_id=bot_id, option_id=random.choice(answers))
            moment -= timedelta(minutes=random.randint(300, 2000))


def new_post(conn, friends, viewer):
    """En bot skriver i en grupp, oftast i någon som du är med i. Ger (bot-id, inläggs-id) eller None."""
    if not ENABLED:
        return None
    keys = dict(writers(conn))
    members = {}
    for row in conn.execute("SELECT group_id, user_id FROM group_members WHERE accepted"):
        members.setdefault(row["group_id"], set()).add(row["user_id"])
    groups = [row for row in conn.execute("SELECT id, name FROM user_groups").fetchall()
              if any(user_id in keys for user_id in members.get(row["id"], ()))]
    used = recent_texts(conn)
    for group in pick(groups, 5, lambda row: 8 if viewer["id"] in members[row["id"]] else 1):
        here = {keys[user_id]: user_id for user_id in members[group["id"]] if user_id in keys}
        lines = [line for line in OWN.get(group["name"], []) if line[0] in here]
        if not lines or random.random() < 0.1:
            who = random.choice(list(here))
            lines = [(who, line) for line in IN_YOURS.get(who) or IN_YOURS["en" if who in ENGLISH else "sv"]]
        who, text, *options = random.choice(lines)
        text = fill_in(text, grupp=group["name"])
        if text in used:
            continue
        post_id = insert(conn, "posts", user_id=here[who], group_id=group["id"], text=text)
        botlife.on_post(conn, post_id, friends, mine=False)
        if options:
            add_options(conn, post_id, options[0])
            on_poll(conn, post_id, friends)
        return here[who], post_id
    return None


def on_created(conn, group, friends):
    """Du har startat en grupp. Några bottar går med, i en privat bara de som är dina vänner."""
    if not ENABLED:
        return
    sulking = botlife.angry_at(conn, group["owner_id"])
    people = [w for w in writers(conn) if w[0] not in sulking and (w[0] in friends or not group["private"])]
    for bot_id, _ in pick(people, random.randint(3, 7), lambda w: 4 if w[0] in friends else 1):
        plan(conn, random.triangular(15, 400, 60), "join_group", bot=bot_id, group=group["id"])


def on_asked(conn, group, user_id):
    """Du vill gå med i en bots privata grupp."""
    if ENABLED and group["owner_id"] in dict(writers(conn)):
        plan(conn, random.triangular(10, 120, 30), "answer_group", group=group["id"], user=user_id)


def do_join_group(conn, bot, group):
    row = conn.execute("SELECT private FROM user_groups WHERE id = ?", (group,)).fetchone()
    if row:
        conn.execute("INSERT OR IGNORE INTO group_members (group_id, user_id, accepted) VALUES (?, ?, ?)",
                     (group, bot, not row["private"]))


def do_answer_group(conn, group, user):
    """Oftast ja. Annars får man fråga igen."""
    owner = conn.execute("SELECT owner_id FROM user_groups WHERE id = ?", (group,)).fetchone()
    if not owner:
        return None
    if random.random() < 0.8 and owner["owner_id"] not in botlife.angry_at(conn, user):
        conn.execute("UPDATE group_members SET accepted = 1 WHERE group_id = ? AND user_id = ?", (group, user))
    else:
        conn.execute("DELETE FROM group_members WHERE group_id = ? AND user_id = ? AND NOT accepted", (group, user))
    return "group", user


botlife.ACTIONS.update(join_group=do_join_group, answer_group=do_answer_group)
