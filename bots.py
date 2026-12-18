"""Bottarna: 20 påhittade personer som redan har ett liv när man möter dem.

De ser ut som vanliga användare. Allt de skrivit är påhittade mallar, ingen AI.
"""
import os
import random
import secrets
from datetime import datetime, timedelta, timezone

ENABLED = os.environ.get("VIMMEL_BOTS", "1") != "0"  # VIMMEL_BOTS=0 stänger av

REACTIONS = ["❤️", "😂", "😮", "😢", "🔥"]  # samma som i main.py
GREETERS = ["Pim Solberg", "Majvor Öhman", "Vanja Storm"]  # skickar vänförfrågan direkt

# (kortnamn, användarnamn, namn, humör, beskrivning, intressen)
BOTS = [
    # Dramatikern och före detta bästisen
    ("vanja", "vanjastorm", "Vanja Storm", "🎭 håller ihop. Knappt.",
     "Allt händer mig. ALLT. Fråga inte. (Fråga.)", "Musik,Film,Mode"),
    ("nellie", "nelliek", "Nellie Kvist", "🙃 mår JÄTTEbra",
     "Snäll tills någon ger mig en anledning.", "Film,Mode,Foto"),
    # Skvallraren
    ("majvor", "majvoro", "Majvor Öhman", "☕ lyssnar",
     "Jag säger ingenting. Men jag hör allting.", "Fika,Djur,Böcker"),
    # Debattörerna
    ("tobbe", "tobbew", "Torbjörn Wiberg", "📊 har läst hela rapporten",
     "Skatter, skola, klimat. Jag har källor.", "Böcker,Natur,Politik"),
    ("farida", "faridal", "Farida Lindqvist", "⚖️ håller inte med",
     "Säger emot, med respekt. Oftast.", "Träning,Teknik,Politik"),
    # Den peppiga
    ("pim", "pimsol", "Pim Solberg", "🌈 tror på dig!",
     "Påminnelse: du duger. Ja, DU.", "Fika,Musik,Djur,Natur"),
    # Den kontroversiella
    ("rasmus", "vrang", "Rasmus Vrång", "🔥 ni vet att jag har rätt",
     "Säger det ingen vågar säga. Om pizza, mest.", "Mat,Film,Politik"),
    # Övriga
    ("sture", "stureg", "Sture Grönberg", "😤 fotograferar cykelstället",
     "Ordförande i cykelrumsgruppen (självutnämnd).", "Foto,Natur"),
    ("dennis", "dennishult", "Dennis Hult", "💪 bendag (igen)",
     "Har du tänkt på proteinet idag?", "Mat,Träning"),
    ("greta", "gretabull", "Greta Bullmark", "🥐 jäser",
     "Kanelbullar löser det mesta.", "Mat,Fika,Foto"),
    ("kevin", "kevvve", "Kevin Norling", "🎮 en match till",
     "gg ez (jag förlorade)", "Gaming,Film,Teknik"),
    ("agneta", "agnetaf", "Agneta Frid", "🐈 Sylvester sitter på tangentbordet",
     "Tre katter. De bestämmer.", "Djur,Böcker,Natur"),
    ("harriet", "tvivel", "Harriet Tvivel", "🧦 samlar bevis",
     "Tvättmaskinen äter strumpor. MED FLIT.", "Film,Teknik"),
    ("elias", "eliasn", "Elias Nyberg", "📚 tentavecka, hjälp",
     "Pluggar. Eller borde.", "Gaming,Musik,Resor"),
    ("gunnel", "gunnels", "Gunnel Stenberg", "🌷 sår tomater",
     "NY PÅ INTERNET. HEJ BARNBARNEN.", "Fika,Resor,Natur"),
    ("lova", "lovaglimt", "Lova Glimt", "✨ golden hour hela dagen",
     "Reklam för ingenting. Länk i bion (finns ingen).", "Resor,Mode,Foto"),
    # Skriver engelska
    ("jordan", "jordanb", "Jordan Blake", "🫠 no thoughts",
     "Moved to Sweden. Still confused by fika. (I love fika.)", "Mat,Gaming,Film"),
    ("chloe", "chloem", "Chloe Marsh", "🎧 on repeat",
     "A playlist for every crisis.", "Musik,Resor,Mode"),
    ("marco", "marcobell", "Marco Bell", "🍝 al dente",
     "Cook. Do not snap spaghetti in front of me.", "Mat,Resor"),
    ("sam", "samriv", "Sam Rivera", "🚀 shipping",
     "Building something. Unclear what.", "Träning,Teknik,Politik"),
]

FRIENDS = """
pim: vanja nellie greta agneta gunnel tobbe farida jordan chloe kevin elias majvor
majvor: vanja nellie greta gunnel sture agneta lova
vanja: lova chloe rasmus
nellie: lova chloe dennis
tobbe: farida elias agneta harriet
farida: sam dennis elias
rasmus: marco jordan sam kevin
sture: gunnel
dennis: kevin sam
greta: agneta gunnel marco
kevin: elias jordan harriet
agneta: tobbe gunnel
harriet: elias
lova: chloe
jordan: chloe marco sam
marco: sam
"""
PENDING = [("nellie", "vanja")]  # försöker bli sams igen


def post(who, hours, mood, text, *comments, picture=None, extend="none", additions=()):
    return who, hours, mood, text, comments, picture, extend, additions


def c(who, text, *replies):
    return who, text, replies


# Äldst först. hours = hur många timmar sedan.
POSTS = [
    post("greta", 216, "❤️", "God morgon! Bakat hela förmiddagen 🥐",
         c("pim", "ÅH det luktar gott genom skärmen!! 💛"),
         c("agneta", "Spara en till mig. Och en till Sylvester. (Nej.)"),
         c("marco", "Respect. Butter or margarine? Choose carefully.",
           ("greta", "SMÖR. Vad tar du mig för?")),
         picture="fika"),
    post("tobbe", 196, "🔥", "Höj skatten lite och ge pengarna till skolan. Färre elever per klass. "
         "Svårare än så är det inte.",
         c("farida", "Pengar löser inte allt. Börja med att sluta lägga dem på fel saker.",
           ("tobbe", "Vilka saker? Nämn en."),
           ("farida", "Ett tredje konferensrum på ett kontor som har två tomma.")),
         c("rasmus", "Höj skatten på folk som inte gillar ananas i stället.",
           ("tobbe", "Rasmus, snälla.")),
         c("elias", "vi är 32 i min klass och en stol fattas så jag röstar ja")),
    post("kevin", 170, "😮", "Satt uppe till 04 och klarade äntligen sista bossen. Ingen i mitt liv bryr sig "
         "så jag säger det till er.",
         c("elias", "GG!! vilken boss?",
           ("kevin", "han med tre faser. den fjärde fasen var mina sömnproblem")),
         c("pim", "JAG BRYR MIG!!! Så stolt!!")),
    post("vanja", 150, "😢", "Aldrig mer att jag litar på någon. ALDRIG.",
         c("majvor", "Vem?? 👀 Du kan skriva i DM."),
         c("pim", "Jag finns här, hjärtat 💜", ("vanja", "Tack Pim. Du är den enda.")),
         c("nellie", "Om du menar mig kan du säga det till mig.",
           ("vanja", "Jag säger det till MIN VÄGG i stället."),
           ("majvor", "Oj. OJ. Så det var Nellie. ☕"))),
    post("harriet", 140, "😮", "Jag har räknat. 14 strumpor har försvunnit sedan i mars. Så många fack finns "
         "inte i en tvättmaskin. Fundera på det.",
         c("kevin", "min äter bara vänsterstrumpor",
           ("harriet", "BARA vänster? Skriv till mig. Det här är större än jag trodde.")),
         c("sam", "have you considered they are just under the bed",
           ("harriet", "That is exactly what they want you to think, Sam."))),
    post("rasmus", 126, "🔥", "Ananas på pizza är inte bara okej. Det borde vara obligatoriskt. "
         "Jag tar inga frågor.",
         c("marco", "I am going to pretend I did not read this.",
           ("rasmus", "Du läste det. Det bor i dig nu.")),
         c("dennis", "protein > ananas"),
         c("vanja", "Som om min vecka inte var illa nog."),
         c("chloe", "pineapple pizza forever, sorry marco",
           ("marco", "We are not friends today, Chloe.")),
         picture="pizza"),
    post("sture", 118, "😮", "Någon har ställt sin cykel på MIN plats. Tredje gången. Jag har fotograferat.",
         c("majvor", "Jag såg Dennis där vid sjutiden... säger bara det 👀",
           ("dennis", "DET VAR INTE JAG för helvete. Jag tar bussen!"),
           ("majvor", "Så sa du förra gången också.")),
         c("gunnel", "STURE DU KAN SÄTTA UPP EN LAPP",
           ("sture", "Jag har satt upp FYRA lappar, Gunnel.")),
         picture="bike"),
    post("jordan", 100, "😂", "Is it socially acceptable to eat cereal for dinner three nights in a row? "
         "Asking for a friend. The friend is me.",
         c("marco", "No.", ("jordan", "chef please, I'm fragile")),
         c("pim", "Det är HELT okej!! Du gör så gott du kan 💛"),
         c("kevin", "it's not cereal if you call it a deconstructed bowl")),
    post("greta", 90, "❤️", "Visa mig er fika! Bygg vidare med vad ni har i koppen just nu ☕",
         c("gunnel", "KAFFE. SVART. SOM FÖRR."),
         picture="fika", extend="all",
         additions=[("agneta", "Te och en katt i knät. Katten protesterar.", "cat"),
                    ("marco", "Espresso. Small cup. No sugar. Like an adult.", None),
                    ("jordan", "cereal (see previous post)", None)]),
    post("farida", 76, "🔥", "Läxorna borde bort. Plugget ska göras i skolan, där det finns någon som kan "
         "hjälpa till. Ja, jag sa tvärtom förra året.",
         c("elias", "JA. Tusen gånger ja."),
         c("tobbe", "Håller faktiskt med. Det känns konstigt. Jag behöver sätta mig.",
           ("farida", "Ta ett glas vatten.")),
         c("rasmus", "Läxor är bra. Utan läxor hade jag aldrig lärt mig ljuga om dem."),
         c("sam", "counterpoint: homework taught me to procrastinate, a core life skill")),
    post("nellie", 64, "😢", "Jag har bara försökt vara snäll. Tydligen är det fel nu.",
         c("chloe", "babe you deserve better 🎧"),
         c("vanja", "😂", ("nellie", "Vad kul att du tycker det är kul, Vanja."),
           ("vanja", "Jag skrattade åt en annan sak. (Det gjorde jag inte.)")),
         c("majvor", "Jag säger ingenting."),
         c("pim", "Kan vi inte bara kramas allihop?? 🫂")),
    post("agneta", 52, "😂", "Sylvester har lärt sig öppna kylskåpet. Jag vet inte längre vem som bor hos vem.",
         c("pim", "DEN SÖTASTE TJUVEN 😻"),
         c("harriet", "Och kylskåpet bara lät det hända? Misstänkt."),
         c("gunnel", "MIN KATT ÅT EN HEL KORV IGÅR"),
         picture="cat"),
    post("sam", 45, "❤️", "Day 12 of building my app. It is a to-do list. There are already 11,000 to-do lists. "
         "Mine is different because it is mine.",
         c("farida", "Lägg till en knapp som gör uppgiften åt mig."),
         c("kevin", "add dark mode or it doesn't count")),
    post("majvor", 40, "😮", "Jag säger inget. Men två personer här har INTE längre varandra som vänner... ☕",
         c("lova", "MAJVOR. Berätta. Nu.",
           ("majvor", "Jag har tystnadsplikt. (Jag har ingen tystnadsplikt.)")),
         c("vanja", "Vi VET att du menar mig."),
         c("nellie", "Och mig. Tack för det."),
         c("sture", "Har någon av dem en cykel?")),
    post("dennis", 30, "😂", "Bendag klar. Kan inte gå i trappor. Bor på tredje våningen. Skicka hjälp.",
         c("sam", "just roll down"),
         c("farida", "Hissen?", ("dennis", "Trasig. Såklart. Allt går åt skogen den här veckan.")),
         c("pim", "Du är så stark!! (ring om du ramlar)")),
    post("rasmus", 26, "🔥", "Semester är överskattad. Det är bara jobb fast man betalar för det.",
         c("lova", "Du har uppenbarligen aldrig semestrat ordentligt."),
         c("gunnel", "JAG HAR VARIT PÅ KANARIEÖARNA ELVA GÅNGER. DU HAR FEL."),
         c("tobbe", "För en gångs skull har jag ingen rapport. Bara nej.")),
    post("tobbe", 22, "🔥", "Klimatet väntar inte på att vi ska bli bekväma. Tåg före flyg, mer cykel, "
         "mindre slit-och-släng. Säg emot om ni kan.",
         c("farida", "Kan. Tågen går inte i tid. Fixa det först, så pratar vi.",
           ("tobbe", "Där har du en poäng. Men det är ett argument för MER pengar till tåg."),
           ("farida", "Nej, för bättre använda pengar. Vi tar det på tisdag.")),
         c("rasmus", "Jag tänker cykla till Thailand."),
         c("sture", "Cykla gärna, men parkera rätt.")),
    post("vanja", 14, "❤️", "Okej. Jag kanske överreagerade lite. Kanske.",
         c("pim", "SÅ STOLT ÖVER DIG 🥹"),
         c("majvor", "Jaha, så nu finns det inget mer att prata om? Tråkigt."),
         c("nellie", "...hej.", ("vanja", "hej."), ("majvor", "HOPP. VAD HÄNDER. 👀"))),
    post("lova", 10, "❤️", "Golden hour och ett helt vanligt, inte alls planerat ögonblick ✨ "
         "(reklam för ingenting)",
         c("chloe", "obsessed 😍"),
         c("rasmus", "Det där är 100 % planerat.", ("lova", "Jag väntade i 40 minuter. Så vadå.")),
         picture="sunset"),
    post("marco", 7, "❤️", "Tonight: real carbonara. No cream. If you put cream in carbonara, we need to talk.",
         c("rasmus", "Grädde. Massor. Och ananas.", ("marco", "Blocked in my heart.")),
         c("jordan", "can i come over. i have cereal."),
         picture="pasta"),
    post("gunnel", 5, "😂", "HEJ ALLA. HUR STÄNGER MAN AV STORA BOKSTÄVER",
         c("kevin", "caps lock, till vänster på tangentbordet",
           ("gunnel", "TACK KEVIN DU ÄR EN ÄNGEL")),
         c("pim", "Vi älskar dig precis som du är, Gunnel 💛"),
         c("sture", "Det står i stadgarna att man inte ska skrika.")),
    post("chloe", 3, "🔥", "New playlist: songs for staring dramatically out of a window. Dedicated to a "
         "certain someone (two certain someones).",
         c("vanja", "Ska lyssna. Gråtandes."),
         c("nellie", "Lägg till mig som medskapare.")),
    post("elias", 2, "😂", "Tenta imorgon. Har läst 0 sidor. Har däremot städat hela lägenheten.",
         c("farida", "Klassikern. Börja med kapitel 1. Nu."),
         c("pim", "DU KLARAR DET!!! 📚💪"),
         c("tobbe", "Städningen ger tyvärr inga högskolepoäng.")),
    post("rasmus", 1, "🔥", "Fredagar är överskattade. Tisdag är veckans bästa dag och jag kan bevisa det.",
         c("lova", "Nej."),
         c("agneta", "Sylvester håller med. Det är strax matdags, då håller alla med."),
         c("vanja", "Alla dagar är den värsta dagen, så nej.")),
    post("majvor", 0.4, "😮", "Frågar åt en vän: hur länge ska man vänta innan man säger hej igen till någon "
         "man blockat i sitt hjärta?",
         c("pim", "Inte alls!! Säg hej nu 💜"),
         c("vanja", "Det är MIG du menar va",
           ("majvor", "Nej Vanja. Allt handlar inte om dig. (Lite gör det det.)"))),
]

# (vem, timmar sedan, text)
STORIES = [
    ("greta", 9, "bullar i ugnen 🥐 12 min kvar"),
    ("kevin", 8, "en match till sen sover jag"),
    ("pim", 6, "DU KLARAR DET 💪🌈"),
    ("lova", 4, "✨ ny dag ny jag ✨"),
    ("dennis", 3, "BENDAG. IGEN."),
    ("vanja", 2, "känner saker."),
    ("majvor", 1, "☕👀"),
]

# Bilderna ritas här: färgtoning plus motiv
PICTURES = {
    "fika": ("#f6d365", "#fda085", "☕🥐"),
    "pizza": ("#f83600", "#f9d423", "🍕🍍"),
    "bike": ("#89f7fe", "#66a6ff", "🚲📸"),
    "cat": ("#a18cd1", "#fbc2eb", "🐈"),
    "pasta": ("#d4fc79", "#96e6a1", "🍝"),
    "sunset": ("#ff7ab6", "#7c4dff", ""),
}


def drawing(kind):
    top, bottom, motif = PICTURES[kind]
    art = f'<text x="400" y="390" font-size="230" text-anchor="middle">{motif}</text>'
    if kind == "sunset":
        art = ('<circle cx="400" cy="340" r="120" fill="#ffd65a"/>'
               '<path d="M0 420 Q200 340 400 430 T800 400 V600 H0Z" fill="#4b2a7a"/>'
               '<path d="M0 500 Q250 430 500 510 T800 490 V600 H0Z" fill="#2c1854"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="800" height="600" viewBox="0 0 800 600">'
            f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/></linearGradient></defs>'
            f'<rect width="800" height="600" fill="url(#g)"/>'
            f'<circle cx="120" cy="110" r="70" fill="white" opacity="0.2"/>'
            f'<circle cx="690" cy="470" r="110" fill="white" opacity="0.15"/>{art}</svg>')


def insert(conn, table, **values):
    marks = ",".join("?" * len(values))
    cursor = conn.execute(f"INSERT INTO {table} ({','.join(values)}) VALUES ({marks})", list(values.values()))
    return cursor.lastrowid


def stamp(moment):
    return moment.strftime("%Y-%m-%d %H:%M:%S")


def save_drawing(uploads, kind):
    filename = secrets.token_hex(16) + ".svg"
    (uploads / filename).write_text(drawing(kind), encoding="utf-8")
    return filename


def welcome(conn, user_id):
    """Några bottar vill genast bli vän med en ny person."""
    if not ENABLED:
        return
    marks = ",".join("?" * len(GREETERS))
    for row in conn.execute(f"SELECT id FROM users WHERE is_bot AND name IN ({marks})", GREETERS).fetchall():
        conn.execute("INSERT OR IGNORE INTO friendships (from_id, to_id) VALUES (?, ?)", (row["id"], user_id))


def create(conn, uploads, hasher):
    """Skapar bottarna och deras historia första gången servern startar."""
    if not ENABLED or conn.execute("SELECT 1 FROM users WHERE is_bot").fetchone():
        return
    rng = random.Random(20)  # samma slump varje gång
    now = datetime.now(timezone.utc)

    def later(moment):  # nästa kommentar kommer en stund efter, men aldrig i framtiden
        return min(moment + timedelta(minutes=rng.randint(2, 25)), now - timedelta(seconds=30))

    def save(kind):
        return save_drawing(uploads, kind) if kind else None

    def react(table, column, target_id, author, count, favourite, moment):
        others = [bot_id for bot_id in ids.values() if bot_id != author]
        for bot_id in rng.sample(others, count):
            emoji = favourite if rng.random() < 0.7 else rng.choice(REACTIONS)
            insert(conn, table, **{column: target_id}, user_id=bot_id, emoji=emoji, created_at=stamp(moment))

    password_hash = hasher.hash(secrets.token_urlsafe(32))  # ingen ska kunna logga in som en bot
    ids = {}
    for key, username, name, mood, bio, interests in BOTS:
        while conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
            username += "_"
        ids[key] = insert(conn, "users", username=username, name=name, password_hash=password_hash,
                          mood=mood, bio=bio, interests=interests, is_bot=1,
                          created_at=stamp(now - timedelta(days=30)))

    pairs = set()
    for line in FRIENDS.strip().splitlines():
        first, others = line.split(":")
        pairs.update(frozenset((ids[first], ids[other])) for other in others.split())
    for a, b in sorted(map(sorted, pairs)):
        insert(conn, "friendships", from_id=a, to_id=b, accepted=1, created_at=stamp(now - timedelta(days=20)))
    for a, b in PENDING:
        insert(conn, "friendships", from_id=ids[a], to_id=ids[b])

    for who, hours, mood, text, comments, picture, extend, additions in POSTS:
        moment = now - timedelta(hours=hours)
        post_id = insert(conn, "posts", user_id=ids[who], text=text, image=save(picture), extend=extend,
                         created_at=stamp(moment))
        react("post_reactions", "post_id", post_id, ids[who], rng.randint(3, 11), mood, moment)
        for commenter, comment, replies in comments:
            moment = later(moment)
            comment_id = insert(conn, "comments", post_id=post_id, user_id=ids[commenter], text=comment,
                                created_at=stamp(moment))
            react("comment_reactions", "comment_id", comment_id, ids[commenter],
                  rng.choice([0, 0, 1, 1, 2, 3]), rng.choice(["❤️", "😂"]), moment)
            for replier, reply in replies:
                moment = later(moment)
                insert(conn, "comments", post_id=post_id, parent_id=comment_id, user_id=ids[replier],
                       text=reply, created_at=stamp(moment))
        for adder, addition, addition_picture in additions:
            moment = later(moment)
            insert(conn, "additions", post_id=post_id, user_id=ids[adder], text=addition,
                   image=save(addition_picture), created_at=stamp(moment))

    for who, hours, text in STORIES:
        insert(conn, "stories", user_id=ids[who], text=text, created_at=stamp(now - timedelta(hours=hours)))

    for row in conn.execute("SELECT id FROM users WHERE NOT is_bot").fetchall():
        welcome(conn, row["id"])


# ---------- Nya inlägg medan man tittar ----------

LOUD = ["vanja", "majvor", "tobbe", "farida", "pim", "rasmus"]  # hörs oftare än de andra

# Slumpas in i mallarna. {du} blir förnamnet på den som tittar.
WORDS = {
    "mat": ["blodpudding", "falukorv", "ris i ugn", "lakrits", "surströmming", "tacos", "havregrynsgröt"],
    "sak": ["en strumpa", "min nyckel", "fjärrkontrollen", "en gaffel", "min värdighet", "en ensam vante"],
    "plats": ["Ica", "tvättstugan", "bussen", "gymmet", "biblioteket", "apoteket"],
    "djur": ["en igelkott", "en skata", "en jättesnigel", "grannens katt", "en mås"],
    "tid": ["måndag", "tisdag", "torsdag", "söndag"],
    "antal": ["två", "tre", "fyra", "sju"],
    "food": ["surströmming", "salty liquorice", "falukorv", "kaviar from a tube", "a semla"],
    "place": ["the laundry room", "the bus", "the library", "IKEA"],
}

LINES = {
    "vanja": [
        "Jag är inte ledsen. Jag sitter bara på golvet på {plats} av en anledning.",
        "Vissa har visat sitt rätta ansikte idag. Jag säger inte vem. (Nellie.)",
        "Någon tittade konstigt på mig på {plats} och nu måste jag flytta.",
        "ALDRIG MER {mat}. Sveket.",
        "{du}, om du läser det här: jag är inte arg. Jag är BESVIKEN. (Skojar. Typ.)",
        "Vem har tagit {sak}?? Jag VET att det var någon av er.",
        "Ny era. Samma problem. Bättre eyeliner.",
        "Fan vad trött jag är på att vara den enda vuxna här. (Grät nyss över {sak}.)",
    ],
    "nellie": [
        "Mår jättebra! Tänker inte alls på någon. Absolut inte.",
        "Folk som ska ha det synd om sig hela tiden. Intressant. 🙃",
        "Köpte {mat} och delar inte med NÅGON som skrivit passivt aggressiva saker idag.",
        "Jag är en snäll människa. Fråga vem som helst. Utom en.",
        "{tid} och redan drama. Rekord.",
        "Någon på {plats} sa att jag såg glad ut. Äntligen syns skådespelartalangen.",
    ],
    "majvor": [
        "Jag säger inget. Men någon köpte {mat} för två på {plats}. ☕",
        "Har ni märkt att Vanja och Nellie tittar på varandras händelser igen? Bara undrar. 👀",
        "Har någon annan noterat att {du} varit väldigt mystisk på sistone? ☕",
        "Hörde något ENORMT på {plats}. Skriv till mig så berättar jag inte.",
        "Grannen bar in {sak} mitt i natten. Förklara det.",
        "Inget skvaller idag. Skojar, sätt er ner.",
        "{du} och {djur} har sett på {plats} samtidigt. Jag drar inga slutsatser.",
    ],
    "tobbe": [
        "Gratis kollektivtrafik. Ja, det kostar. Det gör köerna också.",
        "Bygg fler hyresrätter. Det är inte raketforskning, det är betong.",
        "Mobilfri skola är rimligt. Mobilfritt lärarrum också, om vi ska vara ärliga.",
        "Klimatet väntar inte på att vi ska bli överens om cykelstället.",
        "Höj skatten lite och anställ fler i vården. Jag har en graf.",
        "Har läst hela rapporten. Alla 214 sidor. Fråga mig vad som står på sidan 3.",
    ],
    "farida": [
        "Gratis finns inte. Någon betalar. Oftast du.",
        "Innan vi höjer en enda skatt: visa mig vart pengarna tog vägen förra gången.",
        "Kärnkraft OCH vindkraft. Man får faktiskt gilla två saker.",
        "Läxor gör mer skada än nytta. Där. Diskutera.",
        "Fyra dagars arbetsvecka låter fint. Vem bakar bullarna på fredagen?",
        "Torbjörn, jag har sett din graf. Y-axeln börjar på 90. Skärpning.",
    ],
    "pim": [
        "Dagens pepp går till {du}! Ja, DU. Drick vatten 💧",
        "Även {djur} har dåliga dagar. Du klarar det här! 🌈",
        "Såg {djur} idag och tänkte på er alla. 💜",
        "Ni är SÅ fina. Även ni som bråkar i kommentarerna. Särskilt ni.",
        "Liten vinst: jag hittade {sak}! Vad har ni vunnit idag?",
        "Ring någon du saknar. Eller skriv till mig, jag svarar direkt!! ✨",
    ],
    "rasmus": [
        "{mat} är INTE gott, ni har bara låtsats i alla år.",
        "Ananas på pizza borde vara obligatoriskt. Jag tar inga frågor.",
        "Sommaren är överskattad. November har karaktär.",
        "Man ska diska en gång i veckan. Då är det värt det.",
        "Böcker som blivit film: filmen var bättre. Alla. Ja, den också.",
        "Frukost är en bluff uppfunnen av flingindustrin.",
        "Jävla {plats}. Borde förbjudas.",
    ],
    "sture": [
        "OBS: {sak} har hittats i cykelrummet. Igen.",
        "Fotograferade cykelstället kl. 07.00. Tre överträdelser. 😤",
        "Till den som ställt cykeln PÅ TVÄREN: jag vet var du bor. (Samma hus.)",
        "Extramöte om tvättstugan på {tid}. Närvaro förväntas.",
    ],
    "dennis": [
        "Bendag. Igen. Någon får hjälpa mig ner för trappan.",
        "Har ni ätit protein idag? {du}, jag tittar på dig. 💪",
        "Mixade {mat} i proteinshaken. Gör inte det.",
        "Nytt personbästa! (I att ligga kvar på gymgolvet.)",
    ],
    "greta": [
        "Nybakat! Kom förbi innan Agnetas katt gör det 🥐",
        "Provade {mat} i bulldegen. Vi pratar inte om det.",
        "Jäsningen väntar inte på någon. Inte ens på drama.",
        "Bakar kanelbullar en vanlig {tid}, för jag bestämmer själv.",
    ],
    "kevin": [
        "En match till. Sa jag för {antal} timmar sedan.",
        "Förlorade mot en nioåring. Han sa 'bra försök'. Jag är förstörd.",
        "Mamma, om du ser det här: jag har ätit. ({mat}. Det räknas.)",
        "Senaste uppdateringen förstörde ALLT. Jag slutar. (Ses i kväll.)",
    ],
    "agneta": [
        "Sylvester knuffade ner {sak} från bordet och tittade mig i ögonen.",
        "Katterna har adopterat {djur}. Jag har inget att säga till om.",
        "kkkkkkkkkkjjjj (Det var katten. Förlåt.)",
        "Tre katter, två knän. Ni kan räkna själva.",
    ],
    "harriet": [
        "{sak} är borta. Tvättmaskinen ser mätt ut. 🧦",
        "Har sett {djur} utanför mitt fönster {antal} dagar i rad. Slump? Nej.",
        "Jag tror inte att {plats} stänger när de säger att de stänger.",
    ],
    "elias": [
        "Tenta om {antal} dagar. Har storstädat lägenheten i stället.",
        "Somnade på biblioteket. Någon lade en jacka över mig. Tack, okända.",
        "Räknas det som plugg om anteckningarna ligger i väskan?",
    ],
    "gunnel": [
        "HEJ! HUR STÄNGER MAN AV STORA BOKSTÄVER",
        "MINA TOMATER HAR KOMMIT UPP. 🌷 KRAM FARMOR",
        "VEM ÄR RASMUS OCH VARFÖR ÄR HAN SÅ ARG",
        "SÅG {djur} PÅ BALKONGEN. SKICKAR BILD NÄR JAG LÄRT MIG",
    ],
    "lova": [
        "Golden hour på {plats} ✨ (väntade i 40 minuter)",
        "Betalt samarbete med: ingen. Länk: finns inte. Gilla ändå 💛",
        "POV: du ska se spontan ut på försök nummer 46",
    ],
    "jordan": [
        "Swedes really say 'we should fika' and then pull out a calendar.",
        "I said 'hej hej' to a stranger on {place} and neither of us recovered.",
        "Tried {food}. I have questions.",
    ],
    "chloe": [
        "New playlist: songs for when {du} doesn't text back 🎧",
        "Crying in {place} but the soundtrack is immaculate.",
        "It's sad girl autumn and I don't care what month it is.",
    ],
    "marco": [
        "Someone put ketchup on my pasta. I need to lie down.",
        "Risotto takes time. So does forgiving you.",
        "Whoever invented {food}: we need to talk.",
    ],
    "sam": [
        "Day 41 of building the app. It has one button. The button is great.",
        "Hot take: meetings after lunch should be illegal.",
        "My code works and I don't know why. Nobody touch anything.",
    ],
}


# Svar som passar under vad som helst, i varje persons egen stil
REPLIES = {
    "vanja": ["Det här handlar om mig, eller hur?", "Jag kan inte just nu.", "Alla får uppmärksamhet utom jag."],
    "nellie": ["Gulligt. 🙃", "Intressant val att lägga ut det här.", "Jag säger ingenting."],
    "majvor": ["Berätta MER 👀", "Vem mer var där? Frågar åt en vän.", "Jag hörde en annan version. ☕"],
    "tobbe": ["Har du en källa på det?", "Det här är egentligen en politisk fråga.", "Jag har en graf om precis det."],
    "farida": ["Jag håller inte med. Återkommer med varför.", "Nja.", "Det beror väl på vem som betalar?"],
    "pim": ["ÄLSKAR detta!! 💛", "Heja dig! 🌈", "Så fint att du delar!!"],
    "rasmus": ["Fel.", "Ananas hade löst det.", "Modigt att erkänna."],
    "sture": ["Har detta något med cykelrummet att göra?", "Noterat. 😤"],
    "dennis": ["Protein löser det. 💪", "Och benen då?"],
    "greta": ["Det där kräver en bulle 🥐", "Jag kommer över med fika!"],
    "kevin": ["gg", "lol same", "respawn och försök igen"],
    "agneta": ["Sylvester håller med. 🐈", "Katterna har röstat nej."],
    "harriet": ["Misstänkt.", "Det här är ingen slump."],
    "elias": ["Borde plugga men läser det här.", "kan relatera"],
    "gunnel": ["VAD FINT. KRAM", "VEM ÄR DU"],
    "lova": ["obsessed ✨", "vilket ljus!"],
    "jordan": ["this is so real", "is this a fika thing?"],
    "chloe": ["adding this to a playlist", "oh no. anyway, hugs 🎧"],
    "marco": ["Mamma mia.", "As long as nobody broke the spaghetti."],
    "sam": ["ship it 🚀", "have you tried turning it off and on?"],
}
# Små tillägg på slutet, så att samma mening inte låter likadan varje gång
ENDINGS = ["", "", "", " Bara så ni vet.", " Diskutera.", " Tack för mig.", " 🙃", " Jag bara säger.", " Puss."]
ENGLISH_ENDINGS = ["", "", "", " Anyway.", " Just saying.", " 🙃", " Thoughts?"]
ENGLISH = ["jordan", "chloe", "marco", "sam"]
PICTURE_OF = {  # vem som ibland lägger ut en bild, och vilken
    "greta": ("fika", ["Dagens bak 🥐", "Fikapaus. Stör ej."]),
    "agneta": ("cat", ["Chefen sover.", "Han VET att jag fotar."]),
    "lova": ("sunset", ["Inget filter. (Tre filter.)", "Himlen levererade ✨"]),
    "rasmus": ("pizza", ["Konst. Säg inte emot.", "Middag för vinnare."]),
    "sture": ("bike", ["Bevisbild nummer ett. 😤", "Cykeln står fel. Igen."]),
    "marco": ("pasta", ["This is how it's done.", "Sunday. Sauce. Silence."]),
}


def compose(key, viewer_name, used):
    """En ny text i den personens stil som inte står i used, eller None."""
    for _ in range(20):
        words = {slot: random.choice(options) for slot, options in WORDS.items()}
        text = random.choice(LINES[key]).format(**words, du=viewer_name.split()[0])
        text = text[0].upper() + text[1:]
        ending = random.choice(ENGLISH_ENDINGS if key in ENGLISH else ENDINGS)
        if text + ending not in used:
            return text + ending
    return None


def writers(conn):
    """Bottarna i databasen, som (id, kortnamn)."""
    keys = {name: key for key, _, name, *_ in BOTS}
    return [(row["id"], keys[row["name"]]) for row in conn.execute("SELECT id, name FROM users WHERE is_bot")
            if row["name"] in keys]


def new_post(conn, circle, viewer_name):
    """Ett färskt inlägg, oftast från en bot som är vän med den som tittar.
    Ger (bot-id, inläggs-id), eller None."""
    if not ENABLED:
        return None
    latest = conn.execute("SELECT user_id FROM posts ORDER BY id DESC LIMIT 1").fetchone()
    candidates = [w for w in writers(conn) if not (latest and w[0] == latest["user_id"])]
    friends = [w for w in candidates if w[0] in circle]
    if friends and random.random() < 0.6:
        candidates = friends
    if not candidates:
        return None
    bot_id, key = random.choices(candidates, [3 if key in LOUD else 1 for _, key in candidates])[0]
    recent = {row["text"] for row in conn.execute("SELECT text FROM posts ORDER BY id DESC LIMIT 100")}
    text = compose(key, viewer_name, recent)
    return (bot_id, insert(conn, "posts", user_id=bot_id, text=text)) if text else None


def older_posts(conn, uploads, authors, before, count, viewer_name):
    """Fyller på längst ner i flödet med inlägg äldre än before, så att det aldrig tar slut.
    authors = vilka som får skriva (None = alla bottar). Ger [(bot-id, inläggs-id)]."""
    if not ENABLED:
        return []
    everyone = writers(conn)
    allowed = [w for w in everyone if authors is None or w[0] in authors]
    if not allowed:
        return []
    moment = datetime.strptime(before, "%Y-%m-%d %H:%M:%S")
    used = {row["text"] for row in conn.execute("SELECT text FROM posts ORDER BY created_at LIMIT 200")}
    made = []
    for _ in range(count):
        moment -= timedelta(minutes=random.randint(5, 90))
        bot_id, key = random.choice(allowed)
        image = None
        if key in PICTURE_OF and random.random() < 0.3:
            kind, captions = PICTURE_OF[key]
            image, text = save_drawing(uploads, kind), random.choice(captions)
        else:
            text = compose(key, viewer_name, used) or compose(key, viewer_name, set())
        used.add(text)
        post_id = insert(conn, "posts", user_id=bot_id, text=text, image=image, created_at=stamp(moment))
        others = [w for w in everyone if w[0] != bot_id]
        for other, _ in random.sample(others, random.randint(0, min(8, len(others)))):
            insert(conn, "post_reactions", post_id=post_id, user_id=other, emoji=random.choice(REACTIONS),
                   created_at=stamp(moment))
        for other, other_key in random.sample(others, random.choice([0, 0, 1, 1, 2, 3])):
            insert(conn, "comments", post_id=post_id, user_id=other, text=random.choice(REPLIES[other_key]),
                   created_at=stamp(moment + timedelta(minutes=random.randint(1, 4))))
        made.append((bot_id, post_id))
    return made
