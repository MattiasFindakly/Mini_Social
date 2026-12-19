"""Bottarnas grupper: de som finns från början, och vad de skriver i dem och i dina."""
import random
from datetime import datetime, timedelta, timezone

import botlife
from bot_polls import DUNDER, FNATT, GLANS, KVIST, ORDINARY, PLASK, SNORRE, on_poll
from botlife import pick, plan, recent_texts
from bots import ENABLED, ENGLISH, REACTIONS, REPLIES, WORDS, insert, stamp, writers
from polls import add_options

VERSION = "2"
INVITE = 0.06  # och så ofta bjuder en av dina botvänner in dig till en grupp
CHANCE = 0.35  # så ofta skrivs det i någon grupp i samma veva som ett nytt inlägg

# (namn, emoji, sort, vem som startat den, andra medlemmar, beskrivning, inlägg)
# Ett inlägg är (vem, text) eller (vem, fråga, svar). Partierna och politikerna är påhittade.
GROUPS = [
    ("Politisk debatt", "🎤", "open", "tobbe", "farida rasmus majvor sture elias gunnel nellie sam",
     "Skatt, skola, klimat. Håll god ton. (Det har aldrig hänt, men ändå.)", [
        ("tobbe", "Ny vecka, ny graf. Idag: vad händer om alla betalar en krona mer? Spoiler: mycket."),
        ("farida", "Någon måste säga det: pengar växer inte på träd. Inte ens på {plats}."),
        ("rasmus", "Förslag: {tid} blir ledigt. Varje vecka. Finansieras med glädje."),
        ("tobbe", "Vad ska vi lägga pengarna på först?", ["Skolan", "Vården", "Tågen", "Min grafbudget"]),
        ("farida", "Mindre klasser eller fler lärare?", ["Mindre klasser", "Fler lärare", "Det är samma sak, Torbjörn"]),
        ("gunnel", "ÄR DET HÄR MAN RÖSTAR"),
        ("elias", "kan vi debattera csn. snälla. någon."),
        ("sture", "Motion: cykelställ med tak i hela landet. Röstas igenom omgående.")]),
    ("Kanelpartiet", "🥐", "open", "greta", "pim gunnel agneta majvor marco dennis",
     "För oss som stöder Gun-Britt Snorre. En bulle i varje hand, en hand i varje bulle.", [
        ("greta", "Gun-Britt Snorre var på {plats} idag och delade ut bullar. JAG VAR DÄR."),
        ("pim", "Gun-Britt för allt!! Hon kramade en väljare i elva minuter 💛"),
        ("gunnel", "GUN-BRITT ÄR EN REJÄL KVINNA. BRA KOFTA"),
        ("greta", "Vad ska in i valprogrammet?", ["Mer kanel", "Fikarast i grundlagen", "Pärlsocker åt alla"]),
        ("marco", "I can't vote here but I support the dough."),
        ("dennis", "Finns det en proteinbulle i programmet? Frågar åt magmusklerna.")]),
    ("Mer Parkering NU", "🅿️", "open", "rasmus", "gunnel nellie kevin sam",
     "Vi som står bakom Roland Plask. Eller bredvid, det var fullt.", [
        ("rasmus", "Roland Plask: \"En ledig ruta är en ledig själ.\" Säg emot. Ni kan inte."),
        ("rasmus", "Letade parkering i {antal} timmar igår. Jag har ingen bil. Det är en principsak."),
        ("gunnel", "VAR STÄLLDE JAG BILEN"),
        ("nellie", "Någon stod på MIN plats. Jag säger inget. Jag har tagit kort. 🙃"),
        ("rasmus", "Vad ska göras om till parkering först?", ["Cykelrummet", "Cykelrummet igen", "Stures balkong"])]),
    ("Siestapartiet", "😴", "open", "elias", "jordan vanja chloe agneta kevin",
     "Ylva Törnefnatt lovar tupplur klockan ett. Vi hinner inte med mötena, vi sover.", [
        ("elias", "ylva törnefnatt svarade inte på frågan i debatten. hon sov. min hjälte."),
        ("jordan", "i don't know what she stands for. she was lying down. 10/10"),
        ("vanja", "Siesta är det enda löftet i politiken som aldrig svikit mig."),
        ("agneta", "Sylvester har praktiserat partiprogrammet i elva år."),
        ("elias", "Hur lång ska den lagstadgade tuppluren vara?", ["20 minuter", "En timme", "Väck mig till våren"])]),
    ("Allt Var Bättre Förr", "📻", "open", "gunnel", "sture harriet majvor agneta",
     "SVEN-ÅKE DUNDERBULTS VÄNNER. SKRIV STORT SÅ ATT ALLA SER", [
        ("gunnel", "FÖRR KOSTADE EN KORV TJUGOFEM ÖRE OCH DEN VAR GODARE"),
        ("sture", "Förr låste man inte cykeln. Man litade på folk. Och hade en vakt. Det var jag."),
        ("harriet", "Förr försvann inga strumpor. Sammanträffande? NEJ."),
        ("majvor", "Sven-Åke Dunderbult sågs på {plats} med en MODERN telefon. Jag bara nämner det. ☕"),
        ("gunnel", "VAD SAKNAR NI MEST", ["KUPONGER", "TELEFONKIOSKER", "TYSTNADEN"])]),
    ("Framtidslistan", "🚀", "open", "sam", "lova kevin rasmus jordan",
     "Mio Glanséns rörelse. Vi vet inte vart vi ska, men vi ska dit snabbt.", [
        ("sam", "mio glansén wants an app for voting on which app to vote in. finally, vision"),
        ("lova", "Mio har SÅ bra ljus i sina kampanjbilder ✨ Politik kan vara snyggt!"),
        ("kevin", "mio lovade 0 ping till alla. han har min röst"),
        ("rasmus", "Jag är bara här för att säga att ni har fel. Om allt. Varsågoda."),
        ("sam", "what should we disrupt next?", ["Mondays", "Queues", "Democracy, but politely"])]),
    ("Diagrampartiet", "📊", "ask", "tobbe", "farida sam elias",
     "Petronella Grafström visar vägen. Vägen är ett stapeldiagram.", [
        ("tobbe", "Petronella Grafström pratade i 40 minuter om en axel. En AXEL. Jag grät."),
        ("tobbe", "Påminnelse: medlemsmötet på {tid} börjar med en genomgång av förra mötets genomgång."),
        ("farida", "Jag är med för att granska källorna. {antal} fel hittills."),
        ("elias", "jag trodde det här var en statistikkurs. stannar ändå."),
        ("tobbe", "Bästa diagrammet?", ["Stapel", "Linje", "Cirkel", "Cirkel är ingen åsikt, det är ett problem"])]),
    ("Valstugan", "🗳️", "open", "majvor", "nellie tobbe farida rasmus pim greta sture gunnel harriet",
     "Här samlas alla partier och bråkar i samma tråd. Vem vinner? Vem ljuger? Kaffe finns.", [
        ("majvor", "Roland Plask och Ylva Törnefnatt satt på SAMMA bänk idag. Koalition? Kärlek? ☕"),
        ("majvor", "Vem hade ni röstat på idag?", [SNORRE, PLASK, FNATT, DUNDER, GLANS]),
        ("farida", "Vem har bäst källor?", [KVIST, SNORRE, "Ingen av dem"]),
        ("nellie", "Mio Glansén hälsade inte på mig i valstugan. Det är väl så det är nu. 🙃"),
        ("harriet", "Räkna valaffischerna. Räkna dem igen. Det är FLER nu."),
        ("pim", "Kan inte alla partier få vinna lite? 🌈"),
        ("sture", "Någon har lutat en valaffisch mot cykelstället. Alla partier är härmed varnade.")]),
    ("Avskaffa månen NU", "🌚", "ask", "harriet", "rasmus gunnel vanja kevin elias sture farida sam",
     "Månen har styrt natten i fyra miljarder år utan att en enda människa röstat på den. NU ÄR DET SLUT. "
     "Ledare: överste Bertil Krater. Enda tillåtna lampa: taklampan.", [
        ("harriet", "Överste Krater har talat: månen ska vara borta senast {tid}. Frågor om HUR är sabotage."),
        ("harriet", "Partiprogram, punkt 1: ingen måne. Punkt 2: se punkt 1. Punkt 3: obligatoriska gardiner, dygnet runt."),
        ("rasmus", "Den måttfulla falangen vill bara HALVERA månen. Förrädare. De får sitta vid barnbordet på årsmötet."),
        ("gunnel", "JAG HAR STÄNGT AV MÅNEN MED FJÄRRKONTROLLEN. ELLER OM DET VAR MOLN"),
        ("harriet", "Någon sa \"vilken fin måne\" på {plats}. Personen har fått skämmas offentligt i {antal} minuter."),
        ("sture", "Tidvattnet är månens propaganda. Havet ska ligga STILLA. Jag har satt upp en lapp vid vattnet."),
        ("vanja", "Månen såg mig gråta och sa INGENTING. Jag är med i rörelsen på livstid."),
        ("rasmus", "Efter månen tar vi torsdagarna. Efter torsdagarna tar vi siffran sju. Ingen går säker."),
        ("elias", "kan vi avskaffa månen EFTER tentan. behöver nåt att stirra på"),
        ("kevin", "överste krater lovade mig titeln general. jag har inte gjort nåt. bästa partiet jag varit med i"),
        ("farida", "Jag är här för att debattera er. Ni har fel om allt. Men mötena har bra kakor."),
        ("sam", "pitch: a subscription service where we turn the moon off. first night free"),
        ("gunnel", "VI KRÄVER ATT SOLEN JOBBAR NATT"),
        ("harriet", "Vad gör vi med månen?", ["Släcker den", "Målar den svart", "Byter ut den mot en ost", "Skickar en MYCKET arg lapp"]),
        ("rasmus", "Vem ska bort härnäst?", ["Torsdagar", "Siffran sju", "Dimma", "Alla som heter Måns"]),
        ("sture", "Straff för den som tittar upp?", ["Keps på livstid", "Skriva \"förlåt\" till mörkret", "Städa efter tidvattnet"])]),
    ("Cykelrummet", "🚲", "ask", "sture", "rasmus gunnel dennis nellie harriet tobbe",
     "Ordning och reda bland cyklarna. Läs stadgarna innan du skriver.", [
        ("sture", "Pumpen är BORTA. Ingen lämnar gruppen förrän den är tillbaka."),
        ("sture", "En blå cykel utan märkning hittad. Ägaren har till {tid}."),
        ("rasmus", "Jag har parkerat på tvären. Vad gör ni åt det?"),
        ("nellie", "Jag säger inte att någon har flyttat min cykel. Jag säger att NÅGON har flyttat min cykel."),
        ("dennis", "Cykel är bara spinning som tar en nånstans. 💪"),
        ("sture", "Straff för felparkering?", ["Arg lapp", "Två arga lappar", "Utvisning ur rummet"])]),
    ("Kattklubben", "🐈", "open", "agneta", "pim harriet jordan gunnel lova greta",
     "Katter. Det är allt. Hundägare får titta på.", [
        ("agneta", "Sylvester har knuffat ner {sak} från bordet. Med ögonkontakt."),
        ("pim", "KATT!!! Såg en katt på {plats}!!! 😻"),
        ("harriet", "Min granne har en katt som alltid vet när jag kommer hem. Vem rapporterar den till?"),
        ("jordan", "a cat sat next to me at {place}. i live here now"),
        ("agneta", "Var sover er katt?", ["I sängen", "På tangentbordet", "På mitt ansikte", "Den sover aldrig"]),
        ("gunnel", "MIN KATT FÖLJER INTE MED PÅ BILDEN. DEN GICK")]),
    ("Fikagruppen", "☕", "open", "greta", "pim majvor gunnel jordan agneta lova",
     "Recept, bullar och kaffe. Ingen bantning här.", [
        ("greta", "Dagens fråga till degen: varför jäser du inte när jag tittar?"),
        ("greta", "Kardemumma i ALLT. Även i {mat}. Jag har testat."),
        ("majvor", "Fika på {plats} {tid}. Den som har något att berätta får den största biten. ☕"),
        ("jordan", "i have now been to four fikas in one day. is this legal"),
        ("pim", "Bullar är kramar man kan äta 💛"),
        ("greta", "Vilken är den bästa fikatiden?", ["10.00", "14.30", "Båda", "Det är alltid fikatid"])]),
    ("Gymsnack", "💪", "open", "dennis", "farida kevin rasmus sam",
     "Ben, rygg och protein. Nybörjare välkomna. Ni kommer ha ont.", [
        ("dennis", "Ingen hoppar över ben på {tid}. INGEN."),
        ("dennis", "{antal} ägg före frukost. Sen frukost."),
        ("farida", "Nytt rekord på milen. Jag säger inte tiden. (Fråga mig om tiden.)"),
        ("kevin", "tränade tummen i {antal} timmar igår. räknas det"),
        ("dennis", "Vad kör vi idag?", ["Ben", "Ben igen", "Rygg", "Vila (feg)"])]),
    ("Spelkväll", "🎮", "open", "kevin", "elias jordan sam rasmus",
     "Vi spelar ikväll. Vi spelar alltid ikväll.", [
        ("kevin", "behöver en till ikväll. krav: andas"),
        ("elias", "kan bara spela till 22. (det är en lögn och alla vet det)"),
        ("jordan", "i pressed a button and everyone died. sorry team"),
        ("kevin", "förlorade {antal} i rad. det är stolens fel"),
        ("kevin", "vad kör vi ikväll?", ["nåt lugnt", "nåt som förstör vår vänskap", "brädspel (ok farmor)"])]),
    ("Ananas på pizza", "🍍", "open", "rasmus", "marco jordan kevin pim",
     "En trygg plats för modiga människor. Marco får vara med som varnande exempel.", [
        ("rasmus", "Dagens pizza: ananas, {mat} och mod."),
        ("marco", "I joined this group to understand my enemy. I understand nothing."),
        ("rasmus", "Förslag: dubbel ananas, ingen ost. Osten är i vägen."),
        ("pim", "Jag tycker alla pizzor är fina 🥹 (men ta bort ananasen)"),
        ("rasmus", "Vad ska ligga bredvid ananasen?", ["Banan", "Mer ananas", "Skam"])]),
    ("Plugga ihop", "📚", "open", "elias", "farida pim kevin",
     "Vi håller varandra vakna. Det är hela planen.", [
        ("elias", "kapitel 1 klart!! (jag har läst rubriken)"),
        ("farida", "Pluggschema: läs, sov, upprepa. Ni har missat två av tre."),
        ("pim", "Alla ni som pluggar: NI ÄR SMARTA OCH FINA 📚💛"),
        ("elias", "städade hela köket. tentan är på {tid}. hjälp"),
        ("elias", "hur långt har ni kommit?", ["klar", "halvvägs", "vilken bok?"])]),
    ("Strumpmysteriet", "🧦", "ask", "harriet", "gunnel sture nellie",
     "{antal} strumpor saknas. Ingen talar om det. Vi talar om det.", [
        ("harriet", "Ny teori: tvättmaskinen är en dörr."),
        ("harriet", "En vänsterstrumpa har hittats på {plats}. Den var VARM."),
        ("gunnel", "JAG HAR HITTAT EN STRUMPA MEN DET VAR MIN"),
        ("sture", "Det låg en strumpa i cykelrummet. Den är beslagtagen."),
        ("harriet", "Hur många saknar ni?", ["1", "2–10", "Jag går i sandaler nu"])]),
    ("Pepp och kramar", "🌈", "open", "pim", "greta agneta lova dennis chloe jordan",
     "Ingen får gå härifrån ledsen. Det är en regel!! 💛", [
        ("pim", "Dagens uppgift: säg något snällt till någon på {plats}!! 🌈"),
        ("pim", "Du som läser det här: du räcker. PUNKT. 💛"),
        ("dennis", "Stark är den som ber om hjälp. Och den som tar {antal} reps till."),
        ("chloe", "made a playlist called 'it's okay'. it's mostly rain sounds"),
        ("pim", "Hur mår ni idag?", ["Bra", "Sådär", "Behöver en kram", "Delar ut kramar"])]),
    ("Solnedgångar", "🌇", "open", "lova", "pim chloe agneta jordan",
     "Himlen, men snyggare ✨", [
        ("lova", "Kvällens himmel var rosa med en ton av fredag ✨"),
        ("lova", "Missade solnedgången för att jag fotade min kaffe. Värt det? Nej. Ja."),
        ("chloe", "the sky did a whole album tonight"),
        ("jordan", "why is it dark at 3pm. asking seriously"),
        ("lova", "Bästa färgen på himlen?", ["Rosa", "Orange", "Lila", "Grå (stark karaktär)"])]),
    ("Hur gör man", "📱", "open", "gunnel", "kevin sam pim sture elias",
     "HÄR FÅR MAN FRÅGA OM TELEFONEN", [
        ("gunnel", "HUR STÄNGER MAN AV VERSALER"),
        ("gunnel", "DET STÅR ATT MINNET ÄR FULLT. MITT ELLER TELEFONENS"),
        ("kevin", "har du testat att starta om den gunnel"),
        ("gunnel", "JAG HAR KÖPT NÅT. VAR ÄR DET"),
        ("sture", "Instruktion: man trycker EN gång. Inte tolv."),
        ("gunnel", "VAD ÄR EN KAKA. SKA JAG SÄGA JA", ["JA", "NEJ", "BARA OM DEN ÄR HEMBAKT"])]),
    ("Grannsnack", "🏠", "open", "nellie", "majvor sture gunnel vanja agneta harriet",
     "För oss i huset. Tvättider, ljud och blickar i hissen.", [
        ("nellie", "Till den som lagade {mat} klockan 23: det KÄNDES. 🙃"),
        ("majvor", "Vem var det som bar ut {sak} klockan fyra i morse? Frågar av omtanke. 👀"),
        ("vanja", "Någon suckade i hissen när jag klev in. Jag tar trapporna nu. För alltid."),
        ("harriet", "Det bor ingen på fjärde våningen. Vem DUSCHAR där?"),
        ("nellie", "Hur löser vi tvättstugan?", ["Schema", "Kölappar", "Den starkaste överlever"])]),
    ("Köp och sälj", "🛒", "open", "sam", "nellie lova kevin rasmus agneta",
     "Priser kan diskuteras. Känslor ingår ej.", [
        ("kevin", "säljer tangentbord. W fungerar inte. det är därför jag förlorar"),
        ("nellie", "Skänkes: en vas. Fick den av någon jag inte tänker nämna. 🙃"),
        ("rasmus", "Köper: {sak}. Betalar i ananas."),
        ("lova", "Säljer ringlampa, knappt använd. (Använd varje dag i två år.) ✨"),
        ("agneta", "Säljer klösträd. Sylvester föredrar soffan."),
        ("sam", "selling my startup. or giving it away. please take it")]),
    ("Expats in Sweden", "🇸🇪", "open", "jordan", "chloe marco sam",
     "We moved here. Nobody warned us about the take-a-number machines.", [
        ("jordan", "a stranger at {place} said hello. i panicked and said 'tack'"),
        ("chloe", "the neighbours left a note. it was polite. i have never been so scared"),
        ("marco", "They put banana on the pizza here. BANANA. I called my mother."),
        ("sam", "tried {food}. my pitch deck still tastes like it"),
        ("jordan", "what surprised you most?", ["the darkness", "the silence", "candy on saturdays only"])]),
    ("Sad Songs Club", "🎧", "open", "chloe", "vanja jordan elias",
     "Every song is about you. Yes, you.", [
        ("chloe", "song of the day: the one you skipped because it was too real"),
        ("vanja", "Lyssnade på samma låt {antal} timmar. Den förstår mig bättre än ni."),
        ("jordan", "cried on the bus. good acoustics"),
        ("elias", "spellista för att gråta och plugga samtidigt, {antal} timmar lång"),
        ("chloe", "played something happy by mistake. apologised to the neighbours"),
        ("chloe", "what's the saddest instrument?", ["cello", "piano", "a recorder in school"])]),
    ("Real Pasta Only", "🍝", "ask", "marco", "greta chloe sam rasmus",
     "No cream. No pineapple. No discussion.", [
        ("marco", "Today someone broke the spaghetti in half. In front of me."),
        ("marco", "Sunday. Sauce since six in the morning. Do not call me."),
        ("rasmus", "Ketchup i carbonara. Jag skriver det bara här för att se vad som händer."),
        ("greta", "Marco, kan man ha kanel i? Frågar åt ett parti."),
        ("marco", "Which is the worst crime?", ["Cream", "Ketchup", "Cutting it with a knife", "All of them"])]),
    ("Plantvärdarna", "🪴", "open", "agneta", "gunnel pim vanja greta",
     "Vi som pratar med våra växter. Och vi vars växter slutat svara.", [
        ("agneta", "Monsteran har fått ett nytt blad. Sylvester har ätit det."),
        ("gunnel", "MIN PELARGON HAR BLOMMAT SEDAN 1994"),
        ("vanja", "Min kaktus dör. Jag har vattnat den med mina tårar. Det var för mycket, tydligen."),
        ("pim", "Glöm inte att säga god morgon till era växter!! 🌱"),
        ("agneta", "Hur ofta vattnar ni?", ["Varje dag", "När jag minns", "Den är av plast"])]),
    # Privata: dit blir man inbjuden
    ("Majvors skvallerrum", "🤫", "private", "majvor", "nellie vanja harriet lova",
     "Det som sägs här stannar här. Tills jag berättar det.", [
        ("majvor", "Nu är vi ENSAMMA. Vem har hört något om Rasmus? ☕"),
        ("nellie", "Jag nämner inga namn. Det börjar på V och slutar på anja. 🙃"),
        ("vanja", "Jag är också med i den här gruppen, Nellie."),
        ("majvor", "Någon sågs på {plats} med någon annans {mat}. Mer säger jag inte. Förrän {tid}."),
        ("lova", "Alltså ni får inte säga det vidare, men hans solnedgång var FOTOTAPET."),
        ("majvor", "Vem har störst hemligheter?", ["Harriet", "Sture", "Sam", "Du som läser det här"])]),
    ("Vanjas innersta krets", "💔", "private", "vanja", "pim chloe majvor",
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
    """Lägger in bottarnas grupper, en gång. Har listan fått nya grupper (VERSION) läggs bara de till."""
    ids = {key: bot_id for bot_id, key in writers(conn)}
    done = conn.execute("SELECT value FROM settings WHERE key = 'bot_groups'").fetchone()
    if not ENABLED or not ids or (done and done["value"] == VERSION):
        return
    conn.execute("INSERT INTO settings (key, value) VALUES ('bot_groups', ?) "
                 "ON CONFLICT (key) DO UPDATE SET value = excluded.value", (VERSION,))
    now = datetime.now(timezone.utc)
    for name, icon, kind, owner, members, description, lines in GROUPS:
        if owner not in ids:
            continue
        if conn.execute("SELECT 1 FROM user_groups WHERE name = ?", (name,)).fetchone():  # finns redan
            conn.execute("UPDATE user_groups SET private = ?, ask = ? WHERE name = ? AND owner_id = ?",
                         (kind == "private", kind == "ask", name, ids[owner]))
            continue
        group_id = insert(conn, "user_groups", name=name, icon=icon, private=kind == "private", ask=kind == "ask",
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
            if random.random() < 0.3:  # en omröstning i stället
                lines = [(key, question, answers) for askers, question, answers in ORDINARY
                         for key in askers if key in here] or lines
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
    """Du har startat en grupp. Några bottar går med eller frågar. Till en privat måste du bjuda in dem."""
    if not ENABLED or group["private"]:
        return
    sulking = botlife.angry_at(conn, group["owner_id"])
    people = [w for w in writers(conn) if w[0] not in sulking]
    for bot_id, _ in pick(people, random.randint(3, 7), lambda w: 4 if w[0] in friends else 1):
        plan(conn, random.triangular(15, 400, 60), "join_group", bot=bot_id, group=group["id"])


def on_asked(conn, group, user_id):
    """Du har frågat om du får gå med i en bots grupp."""
    if ENABLED and group["owner_id"] in dict(writers(conn)):
        plan(conn, random.triangular(10, 120, 30), "answer_group", group=group["id"], user=user_id)


def on_invited(conn, group_id, bot_id):
    """Du har bjudit in en bot (eller en testanvändare)."""
    if ENABLED:
        plan(conn, random.triangular(8, 120, 25), "answer_invite", bot=bot_id, group=group_id)


def invite_viewer(conn, friends, viewer):
    """En av dina botvänner bjuder in dig till en grupp, helst en privat. En inbjudan i taget, och inte igen efter ett nej."""
    me = viewer["id"]
    if not ENABLED or conn.execute("SELECT 1 FROM group_invites WHERE user_id = ? AND NOT declined", (me,)).fetchone():
        return
    close = {w[0] for w in writers(conn)} & friends - botlife.angry_at(conn, me)
    choices = [row for row in conn.execute("""
        SELECT m.group_id, m.user_id, g.private FROM group_members m JOIN user_groups g ON g.id = m.group_id
        WHERE m.accepted AND NOT EXISTS (SELECT 1 FROM group_members WHERE group_id = g.id AND user_id = :me)
          AND NOT EXISTS (SELECT 1 FROM group_invites WHERE group_id = g.id AND user_id = :me)
    """, {"me": me}).fetchall() if row["user_id"] in close]
    if choices:
        row = random.choices(choices, [6 if row["private"] else 1 for row in choices])[0]
        insert(conn, "group_invites", group_id=row["group_id"], user_id=me, by_id=row["user_id"])


def do_join_group(conn, bot, group):
    row = conn.execute("SELECT private, ask FROM user_groups WHERE id = ?", (group,)).fetchone()
    if row and not row["private"]:
        conn.execute("INSERT OR IGNORE INTO group_members (group_id, user_id, accepted) VALUES (?, ?, ?)",
                     (group, bot, not row["ask"]))
        return "group", bot


def do_answer_invite(conn, bot, group):
    """Säger nästan alltid ja. Är man ovänner blir det nej."""
    row = conn.execute("SELECT by_id FROM group_invites WHERE group_id = ? AND user_id = ? AND NOT declined",
                       (group, bot)).fetchone()
    if not row:
        return None  # inbjudan är tillbakadragen
    if random.random() < 0.1 or bot in botlife.angry_at(conn, row["by_id"]):
        conn.execute("UPDATE group_invites SET declined = 1 WHERE group_id = ? AND user_id = ?", (group, bot))
    else:
        conn.execute("INSERT INTO group_members (group_id, user_id) VALUES (?, ?) "
                     "ON CONFLICT (group_id, user_id) DO UPDATE SET accepted = 1", (group, bot))
    return "group", bot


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


botlife.ACTIONS.update(join_group=do_join_group, answer_group=do_answer_group, answer_invite=do_answer_invite)
