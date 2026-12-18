"""Bottarnas liv medan man tittar: de reagerar, svarar, skvallrar, blir ovänner och sams.

Det som ska hända senare läggs i tabellen bot_plans, med hur många sekunder det är kvar (wait).
Tempo-reglaget bestämmer hur fort sekunderna går. Sorterna är:
  react    en emoji på ett inlägg eller en kommentar
  thread   kommentarer som kommer en i taget i samma tråd
  answer   ja eller nej till en vänförfrågan
  unfriend, befriend, request   ändrar vänskaper
  scene    ett inlägg i ett drama. Väntar på sin tur bland de vanliga nya inläggen.
"""
import json
import os
import random
import re

from bots import ENABLED, ENGLISH, LOUD, REACTIONS, REPLIES, WORDS, compose, insert, writers

DRAMA = float(os.environ.get("VIMMEL_DRAMA", "0.15"))  # så stor del av de nya inläggen är drama
PER_TICK = 8       # högst så många saker händer på en gång

# ---------- Vad de säger ----------
# {du} = den de pratar med, {den} = en annan person

# Ord de känner igen. "sv" och "en" är för dem som inte har något eget att säga om saken.
TOPICS = {
    "arg": (r"\b(fan|jävl\w*|skiten|idiot\w*|käften|dumma?|hatar|shut up|stupid)\b", {
        "vanja": ["Så pratar man inte till MIG, {du}. Jag skakar."],
        "nellie": ["Vilket språk. Mår du bra, {du}? 🙃"],
        "majvor": ["Oj, {du}. Det där sparar jag. ☕"],
        "pim": ["Jag hör att du är arg, {du}. Kram ändå!! 🫂"],
        "rasmus": ["Äntligen någon med lite jävlar anamma."],
        "sture": ["Svordomar är inte tillåtna enligt stadgarna, {du}."],
        "gunnel": ["{du}! TVÄTTA MUNNEN. KRAM GUNNEL"],
        "sv": ["Ta ett djupt andetag, {du}.", "Skärp dig, {du}. (Men jag fattar.)"],
        "en": ["whoa, easy {du}", "okay {du}, go drink some water"]}),
    "förlåt": (r"\b(förlåt|ursäkta|sorry)\b", {
        "vanja": ["Jag förlåter. Jag glömmer inte. Men jag förlåter."],
        "nellie": ["Tack. Det var allt jag ville höra. (Säg det en gång till.)"],
        "pim": ["Du har INGET att be om ursäkt för, {du} 💜"],
        "rasmus": ["Ursäkta dig aldrig. Dubbla i stället."],
        "sv": ["Ingen fara, {du}.", "Förlåten. Den här gången."],
        "en": ["all good {du}", "forgiven. mostly."]}),
    "tack": (r"\b(tack(?! för mig)|thanks|thank you)\b", {
        "pim": ["ALLTID, {du}!! 💛"],
        "vanja": ["Äntligen någon som uppskattar mig."],
        "majvor": ["Varsågod. Du är skyldig mig en hemlighet nu. ☕"],
        "dennis": ["Tacka inte mig, tacka proteinet. 💪"],
        "gunnel": ["VARSÅGOD LILLA VÄN"],
        "sv": ["Varsågod, {du}!", "Det var så lite så."],
        "en": ["anytime {du}", "you're welcome!"]}),
    "ledsen": (r"\b(ledsen|trött|gråt\w*|grät|ensam|orkar|jobbigt?|sjuk|deppig|sad|tired|lonely)\b", {
        "pim": ["Skickar en JÄTTEKRAM {du} 🫂💜", "Du är inte ensam, {du}. Jag finns här!"],
        "vanja": ["Jag känner exakt så. Fast värre."],
        "greta": ["Bullar hjälper. Jag kommer över. 🥐"],
        "agneta": ["Låna en katt, {du}. Det hjälper alltid. 🐈"],
        "chloe": ["making you a playlist right now, {du} 🎧"],
        "dennis": ["Sov, ät, lyft. I den ordningen. Kram."],
        "majvor": ["Vem har gjort dig ledsen? Namn, tack. 👀"],
        "jordan": ["same. cereal?"]}),
    "glad": (r"\b(glad|lycklig|äntligen|klarade|grattis|födelsedag|kär|happy|finally)\b", {
        "pim": ["JAAA {du}!!! SÅ GLAD FÖR DIN SKULL 🥳"],
        "nellie": ["Vad roligt för dig. Verkligen. 🙃"],
        "vanja": ["Kul att NÅGON har en bra dag."],
        "greta": ["Det här firar vi med tårta! 🎂"],
        "gunnel": ["HURRA HURRA HURRA HURRA"],
        "rasmus": ["Glädje är överskattat. Men grattis, då."]}),
    "pengar": (r"\b(skatt\w*|pengar|lön|lönen|hyran?|dyrt?|budget|tax|taxes|money|rent)\b", {
        "tobbe": ["Höj skatten lite så löser det sig. Jag har en graf.",
                  "Precis därför behöver vi dela på kakan lite rättvisare."],
        "farida": ["Pengarna finns redan. De ligger bara på fel ställe.", "Och vem betalar, {du}? Du gör det."],
        "rasmus": ["Skatt på folk som inte gillar ananas. Klart."],
        "sam": ["what if there was an app for that"]}),
    "skola": (r"\b(skola\w*|läx\w+|plugg\w*|tent\w+|lärare\w*|school|exam|homework)\b", {
        "tobbe": ["Mindre klasser. Jag säger det tills någon lyssnar."],
        "farida": ["Läxorna borde bort. Jag står fast vid det. Just nu."],
        "elias": ["prata inte om det. jag har tenta.", "{du}, ska vi låtsas plugga ihop?"],
        "pim": ["Du är smartast, {du}!! 📚"],
        "rasmus": ["Jag lärde mig mer på rasterna."]}),
    "klimat": (r"\b(klimat\w*|miljö\w*|flyg\w*|tåg\w*|elbil\w*|climate|train)\b", {
        "tobbe": ["Tåg före flyg. Alltid. Även när det är försenat."],
        "farida": ["Klimatet, absolut. Men räkna på det först."],
        "rasmus": ["Jag tänker cykla till Thailand. Vem hänger på?"],
        "sture": ["Den som cyklar ska parkera RÄTT. Det är också miljö."],
        "gunnel": ["PÅ MIN TID GICK VI. ÖVERALLT"]}),
    "djur": (r"\b(katt\w*|hund|hunden|hundar|valp\w*|djur\w*|fågel\w*|cats?|dogs?)\b", {
        "agneta": ["Sylvester vill veta mer. 🐈", "Bild, {du}! Katterna kräver en bild."],
        "pim": ["DJUR!!! 😻😻😻"],
        "harriet": ["Djur vet saker. De säger bara inget."],
        "gunnel": ["MIN KATT HETER OCKSÅ NÅGOT"],
        "jordan": ["animal content is the only good content"]}),
    "mat": (r"\b(mat|pizza\w*|pasta\w*|ananas\w*|spag\w+|middag\w*|lunch\w*|hungrig|food|dinner|hungry)\b", {
        "rasmus": ["Det saknas ananas.", "Har du testat med ananas, {du}? Inte? Precis."],
        "marco": ["No cream. I beg you.", "Who taught you to cook, {du}? I just want to talk."],
        "dennis": ["Hur mycket protein är det i?"],
        "jordan": ["cereal would also work"],
        "greta": ["Och till efterrätt: bullar. 🥐"]}),
    "fika": (r"\b(fika\w*|kaffe\w*|bull\w+|kak\w+|baka\w*|tårta\w*|coffee|cake)\b", {
        "greta": ["NU pratar vi samma språk, {du}. 🥐", "Recept på det. Genast."],
        "majvor": ["Fika? Då vill jag höra ALLT. ☕"],
        "gunnel": ["KAFFE SKA VARA SVART"],
        "pim": ["FIKA LÖSER ALLT 💛☕"],
        "jordan": ["is this a fika? am i invited to the fika?"]}),
    "träning": (r"\b(trän\w+|gym|gymmet|spring\w*|sprang|bendag\w*|workout|running)\b", {
        "dennis": ["ÄNTLIGEN. Vad kör du för vikter, {du}? 💪", "Glöm inte benen, {du}."],
        "farida": ["Bra jobbat. Själv sprang jag en mil före frukost. Säger bara det."],
        "rasmus": ["Träning är bara att bli trött med flit."],
        "sam": ["i track my workouts in an app i built. it crashes."]}),
    "spel": (r"\b(spela\w*|gam(?:e|es|ing)|datorn?)\b", {
        "kevin": ["en match? nu? {du}?", "gg {du}, vilken rank?"],
        "elias": ["borde inte. men okej. jag är på."],
        "jordan": ["i'm terrible at games, add me"]}),
    "hej": (r"\b(hej|hejsan|hallå|tjena|hello|hi|hey)\b", {
        "vanja": ["Hej. Det är inte bra, om du undrar."],
        "pim": ["HEJ {du}!!! Så bra att du är här 💛"],
        "majvor": ["Hej {du}. Något nytt? Vad som helst. 👀"],
        "gunnel": ["HEJ {du}. DET ÄR GUNNEL HÄR"],
        "sv": ["Hej {du}!", "Nämen hej, {du}."],
        "en": ["hey {du}!", "hi {du} 👋"]}),
    "fråga": (r"\?\s*$", {
        "tobbe": ["Bra fråga, {du}. Jag har 214 sidor om det."],
        "harriet": ["Det är precis den frågan DE inte vill att du ställer, {du}."],
        "rasmus": ["Svaret är nej, {du}."],
        "majvor": ["Det vet jag. Men jag säger inget. ☕"],
        "kevin": ["googla det. (jag vet inte heller)"],
        "sv": ["Ingen aning, {du}. Men jag har en åsikt ändå.", "Fråga Torbjörn, han har säkert en rapport."],
        "en": ["no idea {du}, but i support you", "great question {du}. next."]}),
}

# När man skrivit till dem och de inte känner igen något ord
DIRECT = {
    "vanja": ["Det var det elakaste någon sagt. Eller finaste. Jag behöver tänka.", "Tack {du}. Du ser mig."],
    "nellie": ["Okej {du}. Intressant ton. 🙃", "Jag är inte sur, {du}. Varför skulle jag vara sur?"],
    "majvor": ["Får jag citera dig på det, {du}? ☕", "Mhm. Och vem sa det till DIG, {du}?"],
    "tobbe": ["Nu tycker jag att du förenklar, {du}.", "Där har du en poäng, {du}. Jag skriver upp den."],
    "farida": ["Nej {du}. Men jag gillar att du försöker.", "Okej {du}, det där var faktiskt ganska bra."],
    "pim": ["{du}, du är BÄST 🌈", "Exakt så!! Jag blir rörd 🥹"],
    "rasmus": ["Fel igen, {du}. Men snyggt formulerat.", "Det där sa du bara för att du vet att jag har rätt."],
    "sture": ["Har du en cykel, {du}? Frågar av en anledning.", "Jag tar med det till nästa möte."],
    "dennis": ["Stark kommentar, {du}. 💪", "Jag hade skrattat men jag har träningsvärk."],
    "greta": ["Du får en bulle för den, {du} 🥐", "Säg det igen så bränner jag plåten."],
    "kevin": ["haha {du} du är rolig", "gg {du}, du vann den"],
    "agneta": ["Sylvester gick över tangentbordet av glädje, {du}.", "Katterna nickar."],
    "harriet": ["Vem har bett dig skriva det, {du}?", "Jag antecknar det här. 🧦"],
    "elias": ["sant. nu måste jag plugga. (nej)", "{du} du får mig att glömma tentan, tack"],
    "gunnel": ["HUR SVARAR MAN. GICK DET FRAM", "TACK {du} DU ÄR SNÄLL"],
    "lova": ["{du} ✨ stopp ✨", "Får jag använda det som bildtext?"],
    "jordan": ["{du} i have never felt so seen", "lol okay {du}"],
    "chloe": ["{du} that's a song title", "okay but the vibes, {du} 🎧"],
    "marco": ["{du}, you speak with your heart. Wrong, but with heart.", "Come eat, {du}. We discuss."],
    "sam": ["adding that to the roadmap, {du}", "{du} have you considered launching that"],
}
SULKY = {"sv": ["Jag pratar inte med dig just nu, {du}.", "Jaha. NU hör du av dig, {du}."],
         "en": ["not talking to you right now {du}", "oh NOW you write, {du}"]}

# En annan bot lägger sig i tråden, och den andra ({den}) får bita tillbaka
BUTT_IN = {
    "vanja": ["Kul att ni har så trevligt ihop. Utan mig."],
    "nellie": ["{den}, du sa precis tvärtom förra veckan. 🙃"],
    "majvor": ["Oj, {den}. Det där var inte vad du sa till MIG. 👀"],
    "tobbe": ["{den}, får jag be om en källa på det där?"],
    "farida": ["Jag håller med {du}. {den} har fel, som vanligt."],
    "pim": ["Ni är så fina båda två!! Bråka inte nu 💜"],
    "rasmus": ["{den} har fel. {du} har också fel. Varsågoda."],
    "sture": ["Håll er till ämnet. {den}, jag tittar på dig."],
    "harriet": ["Intressant att {den} svarade så SNABBT."],
    "gunnel": ["VAD BRÅKAR NI OM. ÄR DET {den}"],
    "sv": ["Ingen frågade mig, men jag håller med {du}.", "{den}, nu får du ge dig."],
    "en": ["{den} please, {du} is right", "sitting here with popcorn 🍿"],
}
COMEBACK = {"sv": ["{den}, ingen frågade dig.", "Lägg dig inte i, {den}. Fan också.", "Tack för INGET, {den}."],
            "en": ["nobody asked you, {den}", "wow, okay {den}"]}

# Bråk: de två, inlägget (skrivs av den första), och sedan tråden under
FIGHTS = [
    ("vanja", "nellie", "Någon jag kallade vän har skrattat åt mig på {plats}. Hon vet vem hon är. (Nellie.)",
     ("nellie", "Jag skrattade åt EN SKYLT, Vanja."),
     ("vanja", "Skylten hade i så fall mitt ansikte."),
     ("majvor", "Jag var där. Det fanns ingen skylt. ☕"),
     ("nellie", "Vet du vad, då kan vi lika gärna sluta vara vänner.")),
    ("vanja", "nellie", "Nellie har lånat {sak} och lämnat tillbaka FEL. Jag är så jävla trött på det här.",
     ("nellie", "Det var samma. Du har glömt hur den ser ut."),
     ("vanja", "Jag glömmer ALDRIG något."),
     ("pim", "Snälla ni, andas 🫂"),
     ("vanja", "Nej Pim. Nu är det slut. På riktigt.")),
    ("tobbe", "farida", "Farida påstår att min graf är 'vilseledande'. Grafen är perfekt. Höj skatten.",
     ("farida", "Y-axeln börjar på 90, Torbjörn. NITTIO."),
     ("tobbe", "Det står i fotnoten!"),
     ("farida", "Fotnoten är på sidan 211."),
     ("tobbe", "Då har du i alla fall läst den. Adjö, Farida.")),
    ("farida", "tobbe", "Diskuterade skola med Torbjörn i tre timmar. Han svarade med en rapport. Jag ger upp.",
     ("tobbe", "Du bad om källor!"),
     ("farida", "Jag bad om EN."),
     ("rasmus", "Jag har ingen källa och mår utmärkt."),
     ("farida", "Torbjörn, vi behöver en paus. Från varandra.")),
    ("marco", "rasmus", "Rasmus put pineapple on my carbonara. While I was watching.",
     ("rasmus", "Det blev bättre."),
     ("marco", "My grandmother felt that. She called me."),
     ("rasmus", "Hälsa henne att hon har fel."),
     ("marco", "That's it. We are done, Rasmus.")),
    ("sture", "dennis", "Cykelstället kl. 06.40: samma cykel, samma plats, samma DENNIS.",
     ("dennis", "JAG HAR INGEN CYKEL för helvete"),
     ("sture", "Det säger alla med cykel."),
     ("majvor", "Jag såg honom med en hjälm. 👀"),
     ("dennis", "Den är till gymmet! Hejdå Sture.")),
    ("chloe", "lova", "Some people say 'candid photo' and then ask for 46 retakes. Love that for them.",
     ("lova", "Är det här om mig? Det var 43."),
     ("chloe", "i missed my bus, Lova."),
     ("lova", "Och ljuset var PERFEKT. Men visst, tänk på bussen."),
     ("chloe", "unfriending you. the lighting is great for it.")),
    ("kevin", "elias", "Elias loggade ut mitt i finalen för att 'plugga'. Vi förlorade. Jag glömmer inte.",
     ("elias", "jag hade tenta om en timme"),
     ("kevin", "och VI hade en final"),
     ("elias", "jag blev underkänd om det tröstar"),
     ("kevin", "lite. men nej. det är slut mellan oss.")),
]

MAKEUPS = [
    ("nellie", "vanja", "Okej. Jag saknar Vanja. Där, jag sa det. Inga skärmdumpar.",
     ("vanja", "Jag skärmdumpade."),
     ("nellie", "Såklart du gjorde."),
     ("vanja", "Jag saknar dig också. Men jag är fortfarande lite arg."),
     ("nellie", "Deal.")),
    ("vanja", "nellie", "Någon lämnade {mat} utanför min dörr med en lapp: 'förlåt'. Nellie, jag gråter.",
     ("nellie", "Det var inte jag. (Det var jag.)"),
     ("vanja", "Kom hit. NU."),
     ("majvor", "Så det är över redan? Jag hade precis kokat kaffe. ☕")),
    ("tobbe", "farida", "Jag har ritat om grafen. Den börjar på noll nu. Farida hade rätt. Säg det inte till henne.",
     ("farida", "Jag ser det, Torbjörn."),
     ("tobbe", "Fan."),
     ("farida", "Den är fin. Tisdag som vanligt?"),
     ("tobbe", "Tisdag som vanligt.")),
    ("rasmus", "marco", "Jag åt en carbonara utan grädde. Den var... okej. Marco, du kan sluta le nu.",
     ("marco", "I am not smiling. I am crying. Come for dinner."),
     ("rasmus", "Får jag ta med ananas?"),
     ("marco", "In a separate bowl. In another room.")),
    ("sture", "dennis", "RÄTTELSE: cykeln på min plats var min egen gamla cykel. Dennis, jag ber om ursäkt.",
     ("dennis", "TACK. Jag sa ju det. I FYRA MÅNADER."),
     ("sture", "Du får en egen krok i cykelrummet."),
     ("dennis", "Jag har ingen cykel, Sture. Men jag blir rörd. 💪")),
    ("lova", "chloe", "Jag tog EN bild idag. En. Den är suddig och Chloe är med och det är den bästa jag har.",
     ("chloe", "i'm crying on the bus i finally caught"),
     ("lova", "Får jag lägga ut den?"),
     ("chloe", "only with a filter")),
    ("elias", "kevin", "tentan är klar. kevin, jag är din i kväll. alla matcher. förlåt för finalen.",
     ("kevin", "...kl 19?"),
     ("elias", "kl 19"),
     ("kevin", "ok. vi är sams. men du är målvakt")),
]
BROKEN = ["{a} och {b} är INTE vänner längre. Jag säger inget mer. (Fråga mig.) ☕",
          "Jag räknade {a}s vänner i morse och igen nu. En fattas. Den börjar på {b}. 👀"]
HEALED = ["{a} OCH {b} ÄR SAMS!!! Jag GRÅTER 🥹💜", "Kärleken vinner!! {a} och {b} är vänner igen 🌈"]

# När någon blir sur på dig. IGNORED används när du inte har reagerat på deras senaste inlägg.
SULKERS = ["vanja", "nellie", "rasmus", "sture", "harriet", "chloe"]
ANGRY = {
    "vanja": ["Jag trodde att {du} och jag hade något speciellt. Jag hade fel. Igen."],
    "nellie": ["Intressant hur {du} alltid har tid för alla andra. 🙃 Jag noterar."],
    "rasmus": ["{du} har aldrig försvarat ananas offentligt. Det säger allt. Vi är klara."],
    "sture": ["{du} kom inte till cykelrumsmötet. Inget återbud. Detta får konsekvenser."],
    "harriet": ["{du} vet mer om strumporna än hen säger. Jag kan inte ha sådana vänner."],
    "chloe": ["removing {du} from my playlist. and my life. for now."],
}
IGNORED = {
    "vanja": ["{du} reagerade inte på mitt senaste inlägg. Inte ens en emoji. INTE ENS EN EMOJI."],
    "nellie": ["Vissa scrollar bara förbi ens inlägg. {du}, till exempel. Mår jättebra ändå! 🙃"],
    "rasmus": ["{du} vågade inte ens reagera på mitt senaste inlägg. Fegt."],
    "sture": ["{du} har inte reagerat på mitt senaste inlägg. Jag har fört protokoll."],
    "harriet": ["{du} låtsas att mitt senaste inlägg inte finns. Vem betalar hen?"],
    "chloe": ["{du} ignored my last post. new sad playlist in 3, 2, 1..."],
}
SORRY = {
    "vanja": ["Okej {du}. Jag överreagerade. Det händer ALDRIG annars. Vänner igen? 💔➡️❤️"],
    "nellie": ["Förlåt {du}. Jag var lite hård. Jag har skickat en ny vänförfrågan, inget konstigt med det."],
    "rasmus": ["{du}, jag hade inte fel. Men jag saknar någon att ha rätt mot. Kolla dina förfrågningar."],
    "sture": ["Styrelsen (jag) har omprövat beslutet om {du}. Ny vänförfrågan är skickad."],
    "harriet": ["{du} är oskyldig. Strumpan låg bakom maskinen. Förlåt. Vänner? 🧦"],
    "chloe": ["i miss {du}. made a playlist about it. friend request sent 🎧"],
}
# Du har tagit bort en bot som vän
DUMPED = {
    "vanja": ["{du} har tagit bort mig som vän. Jag ligger på golvet. Ring ingen. (Ring.)"],
    "nellie": ["Blev borttagen av {du} idag. Mår jättebra. JÄTTEBRA. 🙃"],
    "pim": ["{du} tog bort mig som vän, men jag hejar på dig ändå!! 💛 (Lite ledsen.)"],
    "rasmus": ["{du} tog bort mig. Sanningen gör ont."],
    "majvor": ["{du} tog bort MIG som vän. Synd, med tanke på allt jag vet. ☕"],
}
GOSSIP = {
    "post": ["{du} skrev \"{citat}\" och ingen frågar vad som EGENTLIGEN menas. Jag frågar. ☕",
             "Har ni sett vad {du} la ut? \"{citat}\" Jag säger inget. Men jag höjer på ögonbrynen. 👀"],
    "comment": ["{du} skrev \"{citat}\" till {den}. Inför ALLA. ☕",
                "Vad är det mellan {du} och {den}? \"{citat}\", liksom. 👀"],
    "friend": ["Jaha, så {du} och {den} är vänner nu. Det trodde man inte för en vecka sedan. ☕",
               "{du} och {den}. Vänner. Jag ger det två veckor. 👀"],
    "count": ["{du} har {antal} vänner. Jag har räknat. Två gånger. ☕"],
}

# ---------- Vänförfrågningar ----------

QUICK = ["pim", "majvor", "gunnel", "greta", "jordan"]
SLOW = ["rasmus", "nellie", "vanja", "sture", "farida", "harriet"]
NO_CHANCE = {"rasmus": 0.5, "nellie": 0.4, "harriet": 0.3, "sture": 0.25, "vanja": 0.2}


# ---------- Hjälpfunktioner ----------

def plan(conn, wait, kind, **data):
    insert(conn, "bot_plans", wait=wait, kind=kind, data=json.dumps(data))


def plans(conn, kind):
    return [json.loads(row["data"]) for row in conn.execute("SELECT data FROM bot_plans WHERE kind = ?", (kind,))]


def first_name(conn, user_id):
    row = conn.execute("SELECT name FROM users WHERE id = ?", (user_id,)).fetchone()
    return row["name"].split()[0] if row else "någon"


def are_friends(conn, a, b):
    return conn.execute("SELECT 1 FROM friendships WHERE accepted AND from_id IN (?, ?) AND to_id IN (?, ?)",
                        (a, b, a, b)).fetchone() is not None


def say(key, options, **words):
    """Väljer en mening, personens egen om den finns."""
    language = "en" if key in ENGLISH else "sv"
    text = random.choice(options.get(key) or options[language]).format(**words)
    return text.upper() if key == "gunnel" else text


def find_topics(text):
    return [lines for pattern, lines in TOPICS.values() if re.search(pattern, text.lower())]


def answer_to(key, text, name, general, used=()):
    """Något som passar till texten: helst om ett ord de känner igen, annars något ur general."""
    language = "en" if key in ENGLISH else "sv"
    topics = find_topics(text)
    for pool in ([line for lines in topics for line in lines.get(key, [])],
                 [line for lines in topics for line in lines.get(language, [])] if general is DIRECT else [],
                 general[key]):
        fresh = [line for line in (line.format(du=name) for line in pool) if line not in used]
        if fresh:
            line = random.choice(fresh)
            return line.upper() if key == "gunnel" else line
    return None


def pick(people, count, weight):
    """Slumpar fram några olika. Högre vikt ger större chans."""
    return sorted(people, key=lambda p: random.random() ** (1 / weight(p)), reverse=True)[:count]


def angry_at(conn, user_id):
    """Bottar som är sura på personen, tills de har bett om förlåt."""
    return {scene["sorry"][0] for scene in plans(conn, "scene") if scene.get("sorry", [0, 0])[1] == user_id}


# ---------- Reaktioner, kommentarer och svar ----------

def choose_emoji(text):
    sad = TOPICS["ledsen"][1] in find_topics(text)
    return random.choices(REACTIONS, [4, 0, 1, 6, 0] if sad else [5, 3, 2, 1, 3])[0]


def on_post(conn, post_id, friends, mine=True):
    """Ett nytt inlägg: planera vilka som reagerar och kommenterar. mine = skrivet av en människa."""
    if not ENABLED:
        return
    post = conn.execute("SELECT user_id, text FROM posts WHERE id = ?", (post_id,)).fetchone()
    sulking = angry_at(conn, post["user_id"])
    people = [w for w in writers(conn) if w[0] != post["user_id"] and w[0] not in sulking]
    close = lambda w: 4 if w[0] in friends else 1
    for i, (bot_id, _) in enumerate(pick(people, random.randint(5, 12) if mine else random.randint(2, 7), close)):
        wait = random.uniform(3, 8) if i == 0 else random.triangular(8, 240, 30)
        plan(conn, wait, "react", table="post", target=post_id, bot=bot_id, emoji=choose_emoji(post["text"]))

    name = first_name(conn, post["user_id"])
    topics = find_topics(post["text"])
    interested = lambda w: close(w) * (5 if any(w[1] in lines for lines in topics) else 1)
    used = set()
    for bot_id, key in pick(people, random.randint(2, 5) if mine else random.choice([0, 1, 1, 2]), interested):
        text = answer_to(key, post["text"], name, REPLIES, used)
        used.add(text)
        lines = [[bot_id, text]]
        if random.random() < 0.25:
            lines += quarrel(conn, people, (bot_id, key), name)
        plan(conn, random.triangular(15, 240, 60), "thread", post=post_id, parent=None, lines=lines)


def quarrel(conn, people, target, name):
    """En annan bot lägger sig i det target skrev, och ibland biter target tillbaka."""
    other_id, other = random.choices([w for w in people if w != target],
                                     [3 if w[1] in LOUD else 1 for w in people if w != target])[0]
    lines = [[other_id, say(other, BUTT_IN, du=name, den=first_name(conn, target[0]))]]
    if random.random() < 0.5:
        lines.append([target[0], say(target[1], COMEBACK, den=first_name(conn, other_id))])
    return lines


def spoken_to(conn, comment, bots_by_id):
    """Vilken bot en kommentar är riktad till, eller None."""
    if comment["parent_id"] is None:
        row = conn.execute("SELECT user_id FROM posts WHERE id = ?", (comment["post_id"],)).fetchone()
        return row["user_id"] if row["user_id"] in bots_by_id else None
    mention = re.match(r"@(\S+)", comment["text"])
    if mention:
        row = conn.execute("SELECT id FROM users WHERE username = ?", (mention[1],)).fetchone()
        if row:
            return row["id"] if row["id"] in bots_by_id else None
    parent = conn.execute("SELECT user_id FROM comments WHERE id = ?", (comment["parent_id"],)).fetchone()
    if parent["user_id"] != comment["user_id"]:
        return parent["user_id"] if parent["user_id"] in bots_by_id else None
    # Din egen tråd: den som skrev där senast
    row = conn.execute("SELECT user_id FROM comments WHERE parent_id = ? AND user_id != ? ORDER BY id DESC LIMIT 1",
                       (comment["parent_id"], comment["user_id"])).fetchone()
    return row["user_id"] if row and row["user_id"] in bots_by_id else None


def on_comment(conn, comment_id, friends):
    """En människa har kommenterat: den hen skrev till svarar oftast, och ibland lägger sig någon i."""
    if not ENABLED:
        return
    comment = conn.execute("SELECT * FROM comments WHERE id = ?", (comment_id,)).fetchone()
    owner = conn.execute("SELECT user_id FROM posts WHERE id = ?", (comment["post_id"],)).fetchone()["user_id"]
    people = writers(conn)
    by_id = dict(people)
    sulking = angry_at(conn, comment["user_id"])
    target = spoken_to(conn, comment, by_id)
    if target is None and owner == comment["user_id"] and comment["parent_id"] is None and random.random() < 0.5:
        close = [w[0] for w in people if w[0] in friends and w[0] not in sulking]
        target = random.choice(close) if close else None  # du kommenterade ditt eget inlägg
    if target is None:
        return

    name = first_name(conn, comment["user_id"])
    key = by_id[target]
    if random.random() < 0.6 and target not in sulking:
        plan(conn, random.uniform(3, 15), "react", table="comment", target=comment_id, bot=target,
             emoji=choose_emoji(comment["text"]))
    if random.random() < 0.9:
        text = re.sub(r"^@\S+\s*", "", comment["text"])
        if target in sulking:
            reply = say(key, SULKY, du=name)
        else:
            used = {row["text"].split(" ", 1)[-1] if row["text"].startswith("@") else row["text"] for row in
                    conn.execute("SELECT text FROM comments WHERE post_id = ?", (comment["post_id"],))}
            reply = answer_to(key, text, name, DIRECT, used) or random.choice(DIRECT[key]).format(du=name)
        if comment["parent_id"]:  # svar på ett svar börjar med @namn, som när människor svarar
            row = conn.execute("SELECT username FROM users WHERE id = ?", (comment["user_id"],)).fetchone()
            reply = f"@{row['username']} {reply}"
        lines = [[target, reply]]
        if random.random() < 0.35:
            lines += quarrel(conn, [w for w in people if w[0] not in sulking], (target, key), name)
        plan(conn, random.uniform(6, 35), "thread", post=comment["post_id"],
             parent=comment["parent_id"] or comment_id, lines=lines)


# ---------- Vänner ----------

def on_request(conn, bot_id, user_id):
    """Du har skickat en vänförfrågan till en bot. Svaret dröjer lite."""
    key = dict(writers(conn)).get(bot_id)
    wait = (random.uniform(8, 20) if key in QUICK else random.uniform(60, 240) if key in SLOW
            else random.uniform(20, 90))
    plan(conn, wait, "answer", bot=bot_id, user=user_id)


def on_removed(conn, bot_id, user_id):
    """Du har tagit bort en bot som vän. De högljudda berättar det för alla."""
    key = dict(writers(conn)).get(bot_id)
    if ENABLED and key in DUMPED:
        plan(conn, random.uniform(20, 60), "scene", who=bot_id, only_if=[bot_id, user_id, False],
             text=say(key, DUMPED, du=first_name(conn, user_id)))


# ---------- Saker som händer ----------

def run_plans(conn, seconds):
    """Låter tiden gå och gör det som är dags. Ger paren vars vänskap kan ha ändrats."""
    if not ENABLED or not conn.execute("SELECT 1 FROM bot_plans LIMIT 1").fetchone():
        return []
    conn.execute("UPDATE bot_plans SET wait = wait - ?", (seconds,))
    due = conn.execute("SELECT * FROM bot_plans WHERE wait <= 0 AND kind != 'scene' ORDER BY wait, id LIMIT ?",
                       (PER_TICK,)).fetchall()
    pairs = []
    for row in due:
        conn.execute("DELETE FROM bot_plans WHERE id = ?", (row["id"],))
        pair = ACTIONS[row["kind"]](conn, **json.loads(row["data"]))
        if pair:
            pairs.append(pair)
    return pairs


def exists(conn, table, row_id):
    return conn.execute(f"SELECT 1 FROM {table} WHERE id = ?", (row_id,)).fetchone() is not None


def do_react(conn, table, target, bot, emoji):
    if exists(conn, f"{table}s", target):  # inlägget kan ha tagits bort medan boten funderade
        conn.execute(f"INSERT OR IGNORE INTO {table}_reactions ({table}_id, user_id, emoji) VALUES (?, ?, ?)",
                     (target, bot, emoji))


def do_thread(conn, post, parent, lines):
    if not exists(conn, "posts", post) or (parent and not exists(conn, "comments", parent)):
        return
    (bot_id, text), *rest = lines
    comment_id = insert(conn, "comments", post_id=post, parent_id=parent, user_id=bot_id, text=text)
    if rest:
        plan(conn, random.uniform(8, 30), "thread", post=post, parent=parent or comment_id, lines=rest)


def do_answer(conn, bot, user):
    key = dict(writers(conn)).get(bot)
    if bot in angry_at(conn, user) or random.random() < NO_CHANCE.get(key, 0):
        conn.execute("DELETE FROM friendships WHERE from_id = ? AND to_id = ? AND NOT accepted", (user, bot))
    else:
        conn.execute("UPDATE friendships SET accepted = 1 WHERE from_id = ? AND to_id = ?", (user, bot))
    return user, bot


def do_unfriend(conn, a, b):
    conn.execute("DELETE FROM friendships WHERE accepted AND from_id IN (?, ?) AND to_id IN (?, ?)", (a, b, a, b))
    return a, b


def do_befriend(conn, a, b):
    conn.execute("INSERT OR IGNORE INTO friendships (from_id, to_id) VALUES (?, ?)", (a, b))
    conn.execute("UPDATE friendships SET accepted = 1 WHERE from_id IN (?, ?) AND to_id IN (?, ?)", (a, b, a, b))
    return a, b


def do_request(conn, bot, user):
    """Boten vill bli vän igen. Har du redan frågat så är det ett ja."""
    conn.execute("INSERT OR IGNORE INTO friendships (from_id, to_id) VALUES (?, ?)", (bot, user))
    conn.execute("UPDATE friendships SET accepted = 1 WHERE from_id = ? AND to_id = ?", (user, bot))
    return bot, user


ACTIONS = {"react": do_react, "thread": do_thread, "answer": do_answer, "unfriend": do_unfriend,
           "befriend": do_befriend, "request": do_request}


# ---------- Nya inlägg och drama ----------

def new_post(conn, friends, viewer):
    """Nästa nya inlägg: ett drama som väntar, ett nytt drama, eller något helt vanligt.
    Ger (bot-id, inläggs-id), eller None."""
    if not ENABLED:
        return None
    for row in conn.execute("SELECT * FROM bot_plans WHERE wait <= 0 AND kind = 'scene' ORDER BY wait, id").fetchall():
        conn.execute("DELETE FROM bot_plans WHERE id = ?", (row["id"],))
        new = play(conn, friends, **json.loads(row["data"]))
        if new:
            return new
    if random.random() < DRAMA:
        for start in pick([feud, gossip, sulk], 3, {feud: 4, gossip: 4, sulk: 2}.get):
            new = start(conn, friends, viewer)
            if new:
                return new
    return everyday_post(conn, friends, viewer)


def everyday_post(conn, friends, viewer):
    latest = conn.execute("SELECT user_id FROM posts ORDER BY id DESC LIMIT 1").fetchone()
    candidates = [w for w in writers(conn) if not (latest and w[0] == latest["user_id"])]
    close = [w for w in candidates if w[0] in friends]
    if close and random.random() < 0.6:
        candidates = close
    if not candidates:
        return None
    bot_id, key = random.choices(candidates, [3 if key in LOUD else 1 for _, key in candidates])[0]
    text = compose(key, viewer["name"], recent_texts(conn))
    return play(conn, friends, bot_id, text) if text else None


def recent_texts(conn):
    return {row["text"] for row in conn.execute("SELECT text FROM posts ORDER BY id DESC LIMIT 100")}


def play(conn, friends, who, text, lines=(), only_if=None, sorry=None):
    """Publicerar ett inlägg. lines = vad som sägs i tråden under. only_if = [a, b, ska de vara vänner?]"""
    if only_if and are_friends(conn, *only_if[:2]) != only_if[2]:
        return None  # läget har ändrats sedan det planerades
    if sorry:
        plan(conn, 0, "request", bot=sorry[0], user=sorry[1])
    if text in recent_texts(conn):
        return None
    post_id = insert(conn, "posts", user_id=who, text=text)
    on_post(conn, post_id, friends, mine=False)
    if lines:
        plan(conn, random.uniform(5, 20), "thread", post=post_id, parent=None, lines=lines)
    return who, post_id


def feud(conn, friends, viewer):
    """Två bottar som är vänner börjar bråka, eller två ovänner blir sams."""
    ids = {key: bot_id for bot_id, key in writers(conn)}
    busy = [{p["a"], p["b"]} for kind in ("unfriend", "befriend") for p in plans(conn, kind)]
    busy += [set(scene["only_if"][:2]) for scene in plans(conn, "scene") if scene.get("only_if")]
    scripts = [(fight, script) for fight, group in ((True, FIGHTS), (False, MAKEUPS)) for script in group]
    random.shuffle(scripts)
    for fight, (first, second, text, *lines) in scripts:
        a, b = ids.get(first), ids.get(second)
        if not a or not b or {a, b} in busy or are_friends(conn, a, b) != fight:
            continue
        words = {slot: random.choice(options) for slot, options in WORDS.items()}
        new = play(conn, friends, a, text.format(**words), [[ids[who], line] for who, line in lines if who in ids])
        if not new:
            continue
        names = {"a": first_name(conn, a), "b": first_name(conn, b)}
        plan(conn, random.uniform(70, 130), "unfriend" if fight else "befriend", a=a, b=b)
        teller = ids.get("majvor" if fight else "pim")
        if teller:  # någon berättar det för alla en stund senare
            plan(conn, random.uniform(150, 240), "scene", who=teller, only_if=[a, b, not fight],
                 text=random.choice(BROKEN if fight else HEALED).format(**names))
        return new
    return None


def gossip(conn, friends, viewer):
    """Skvaller om något du faktiskt har gjort det senaste dygnet."""
    ids = {key: bot_id for bot_id, key in writers(conn)}
    tellers = [ids[key] for key in ("majvor", "majvor", "majvor", "nellie") if key in ids]
    if not tellers:
        return None
    me, name = viewer["id"], viewer["name"].split()[0]
    who = random.choice(tellers)

    def quote(text):
        text = " ".join(text.split())
        return text if len(text) <= 40 else text[:40].rstrip() + "…"

    facts = []
    for row in conn.execute("SELECT text FROM posts WHERE user_id = ? AND text != '' "
                            "AND created_at > datetime('now', '-1 day') ORDER BY id DESC LIMIT 3", (me,)):
        facts.append(("post", {"citat": quote(row["text"])}))
    for row in conn.execute("SELECT c.text, p.user_id FROM comments c JOIN posts p ON p.id = c.post_id "
                            "WHERE c.user_id = ? AND c.parent_id IS NULL AND p.user_id NOT IN (?, ?) AND c.text != '' "
                            "AND c.created_at > datetime('now', '-1 day') ORDER BY c.id DESC LIMIT 3", (me, me, who)):
        facts.append(("comment", {"citat": quote(row["text"]), "den": first_name(conn, row["user_id"])}))
    for row in conn.execute("SELECT from_id + to_id - :me AS other FROM friendships WHERE accepted "
                            "AND :me IN (from_id, to_id) AND :who NOT IN (from_id, to_id) "
                            "AND created_at > datetime('now', '-1 day')", {"me": me, "who": who}):
        facts.append(("friend", {"den": first_name(conn, row["other"])}))
    count = len(friends - {me})
    if count >= 3:
        facts.append(("count", {"antal": count}))
    random.shuffle(facts)
    for kind, words in facts:
        new = play(conn, friends, who, random.choice(GOSSIP[kind]).format(du=name, **words))
        if new:
            return new
    return None


def sulk(conn, friends, viewer):
    """En bot som är din vän blir sur, tar bort dig och ber om förlåt efter ett tag."""
    me, name = viewer["id"], viewer["name"].split()[0]
    people = writers(conn)
    ids = {key: bot_id for bot_id, key in people}
    close = [w for w in people if w[0] in friends]
    sulkers = [w for w in close if w[1] in SULKERS]
    if len(close) < 3 or not sulkers or angry_at(conn, me):
        return None  # högst en i taget, och bara om man har några vänner kvar
    bot_id, key = random.choice(sulkers)
    ignored = conn.execute("SELECT NOT EXISTS (SELECT 1 FROM post_reactions WHERE post_id = posts.id AND user_id = ?) "
                           "AS ignored FROM posts WHERE user_id = ? ORDER BY id DESC LIMIT 1", (me, bot_id)).fetchone()
    text = say(key, IGNORED if ignored and ignored["ignored"] and random.random() < 0.6 else ANGRY, du=name)
    lines = [[ids["majvor"], f"Oj. Vad har {name} gjort NU? 👀"]] if "majvor" in ids else []
    new = play(conn, friends, bot_id, text, lines)
    if new:
        plan(conn, random.uniform(20, 50), "unfriend", a=bot_id, b=me)
        plan(conn, random.uniform(300, 700), "scene", who=bot_id, sorry=[bot_id, me], text=say(key, SORRY, du=name))
    return new
