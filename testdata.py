"""Fyller Vimmel med passiva testanvändare, eller tar bort dem igen. Servern får vara igång.

    venv\\Scripts\\python testdata.py          lägger till 1000
    venv\\Scripts\\python testdata.py 200      lägger till 200
    venv\\Scripts\\python testdata.py bort     tar bort alla testanvändare

De har profil, vänner och några gamla inlägg, men skriver inget nytt.
"""
import random
import secrets
import sys
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher

from core import db, delete_images
from memory import INTERESTS

TEST_USER = 2  # users.is_bot: 0 = människa, 1 = bot, 2 = testanvändare

FIRST = """Alva Arvid Asta Axel Bodil Cleo Dag Disa Ebbe Edda Einar Elin Elon Embla Emil Esme Fanny Folke Frans Freja
Gillis Gry Hedda Helge Hilma Holger Ida Idun Inez Ivar Jarl Joel Juni Kerstin Kim Klara Lage Leia Linus Loke Lovis Maj
Malte Melker Mira Moa Nils Nora Olle Orvar Otto Pil Ragnar Ronja Rut Saga Sigge Signe Siri Sixten Stina Svea Tage Tea
Tilde Tim Tor Tove Tuva Ture Uno Vera Vidar Viggo Vilma Ville Viola Wilma Ylva Yngve Åke Åsa Ängla Öivind""".split()
# Hopsatta efternamn som ingen riktig person har
LAST = [start + end for start in "Björk Sten Lind Ek Sjö Gran Ljung Alm Hav Vind Sol Fjäll Ros Kvist Löv Norr Älv Dal Snö Måne".split()
        for end in "fjäder droppe visa moln tuss glimt bris pärla hatt vinge".split()]

BIOS = {
    "Mat": ["Lagar mat efter känsla. Känslan är smör."], "Fika": ["Tror på tre fikor om dagen.", "Bullar före bilder."],
    "Gaming": ["En bana till, sen ska jag sova."], "Träning": ["Springer långsamt men länge."],
    "Musik": ["Spelar gitarr. Grannarna vet."], "Film": ["Somnar alltid före slutet."],
    "Djur": ["Två katter och en soffa som är deras."], "Resor": ["Helst tåg. Helst fönsterplats."],
    "Mode": ["Samlar på koftor."], "Böcker": ["Läser sista sidan först. Förlåt."],
    "Foto": ["Fotar moln mest."], "Natur": ["Skog, kaffe i termos, tystnad."],
    "Teknik": ["Har nio sladdar som inte passar till något."], "Politik": ["Läser debatter, skriver inte i dem."],
}
MOODS = ["", "", "☕ fikar", "🌧️ inne idag", "🌱 tar det lugnt", "🎧 lyssnar", "📚 läser", "😴 trött", "🚲 ute och cyklar", "✨ nöjd"]
POSTS = {
    "Mat": ["Provade ett nytt recept på {mat}. Brandvarnaren gillade det.", "Någon som har ett bra recept på {mat}?"],
    "Fika": ["Hittade ett café vid {plats}. Säger inte vilket.", "Bakade {antal} bullar. Det finns noll kvar."],
    "Gaming": ["Klarade äntligen bossen. Det tog {antal} kvällar.", "Någon som vill spela något lugnt på {dag}?"],
    "Träning": ["{antal} kilometer idag. Benen har lämnat in en protest.", "Gick till gymmet. Gick hem. Räknas."],
    "Musik": ["Har haft samma låt i huvudet i {antal} dagar.", "Stämde gitarren. Nu låter jag fel på rätt sätt."],
    "Film": ["Såg en film om {sak}. Grät, av någon anledning.", "Tips på en film för en regnig {dag}?"],
    "Djur": ["Mötte en hund vid {plats}. Vi är vänner nu.", "Katten har bestämt att {sak} är dess."],
    "Resor": ["Tåg till {plats}. Fönsterplats!", "Packade {antal} tröjor för en helg."],
    "Mode": ["Köpte en kofta. Nummer {antal}.", "Vem bestämde att man ska ha fickor som inte går att använda?"],
    "Böcker": ["Läste ut en bok i ett svep. Minns inte vad huvudpersonen hette.", "Bytte bok med någon vid {plats}."],
    "Foto": ["Fotade dimman vid {plats}. Det blev en vit bild.", "{antal} bilder på samma moln."],
    "Natur": ["Kantareller! Säger inte var.", "Satt på en sten vid {plats} i en timme. Rekommenderas."],
    "Teknik": ["Startade om. Det hjälpte.", "Lagade {sak} med silvertejp och envishet."],
    "Politik": ["Läste en debatt om cykelvägar i två timmar. Åt middag kallt.", "Röstade i en omröstning om {sak}."],
}
ANYWHERE = ["God morgon från {plats}.", "Första snön! Den smälte på {antal} minuter.", "Hittade {sak} bakom soffan.",
            "Ny här. Hej!", "Är det {dag} än?", "Lånade {sak} av grannen. Nu känner vi varandra.", "Bra dag idag. Det var allt."]
WORDS = {
    "mat": ["ärtsoppa", "raggmunk", "lasagne", "linsgryta", "pannkakor", "fiskpinnar"],
    "plats": ["sjön", "torget", "stationen", "biblioteket", "gamla bron", "skogsbrynet", "kajen"],
    "sak": ["en paraplyställning", "en väckarklocka", "ett pussel", "en stekpanna", "en blomkruka", "en udda handske"],
    "dag": ["onsdag", "torsdag", "fredag", "söndag"],
    "antal": ["tre", "fyra", "sex", "åtta", "elva"],
}


def make_up(count, taken, now):
    """Hittar på profiler, vänskaper och inlägg. Allt är klart innan något skrivs i databasen."""
    stamp = lambda days: (now - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    people = []
    for _ in range(count):
        name = f"{random.choice(FIRST)} {random.choice(LAST)}"
        base = name.lower().translate(str.maketrans("åäöé ", "aaoe_")).replace("_", random.choice([".", "_", ""]))
        username = base
        while username in taken:
            username = f"{base}{random.randint(2, 9999)}"
        taken.add(username)
        interests = random.sample(INTERESTS, random.randint(1, 4))
        posts = []
        for _ in range(random.randint(1, 4)):
            line = random.choice(POSTS[random.choice(interests)] if random.random() < 0.8 else ANYWHERE)
            text = line.format(**{slot: random.choice(some) for slot, some in WORDS.items()})
            posts.append((text[0].upper() + text[1:], stamp(random.uniform(10, 70))))
        people.append({"username": username, "name": name, "mood": random.choice(MOODS), "posts": posts,
                       "bio": random.choice(BIOS[interests[0]]) if random.random() < 0.8 else "",
                       "interests": ",".join(interest for interest in INTERESTS if interest in interests),
                       "created_at": stamp(random.uniform(71, 300))})
    # De flesta känner folk "i närheten", så att det blir gemensamma vänner
    pairs = set()
    for i in range(count):
        for _ in range(random.randint(2, 9)):
            other = (i + random.randint(1, 25)) % count if random.random() < 0.8 else random.randrange(count)
            if other != i:
                pairs.add((min(i, other), max(i, other)))
    return people, sorted(pairs), stamp


def add(count):
    with db() as conn:
        if "is_bot" not in [row["name"] for row in conn.execute("PRAGMA table_info(users)")]:
            sys.exit("Starta Vimmel en gång först, så att databasen finns.")
        already = conn.execute("SELECT COUNT(*) FROM users WHERE is_bot = ?", (TEST_USER,)).fetchone()[0]
        if already:
            sys.exit(f"Det finns redan {already} testanvändare. Ta bort dem först:  testdata.py bort")
        taken = {row["username"] for row in conn.execute("SELECT username FROM users")}
    people, pairs, stamp = make_up(count, taken, datetime.now(timezone.utc))
    password_hash = PasswordHasher().hash(secrets.token_urlsafe(32))  # ingen ska kunna logga in som dem
    with db() as conn:
        ids = [conn.execute(
            "INSERT INTO users (username, name, password_hash, mood, bio, interests, is_bot, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (person["username"], person["name"], password_hash, person["mood"], person["bio"], person["interests"],
             TEST_USER, person["created_at"])).lastrowid for person in people]
        friends = {user_id: [] for user_id in ids}
        for a, b in pairs:
            friends[ids[a]].append(ids[b])
            friends[ids[b]].append(ids[a])
        conn.executemany("INSERT INTO friendships (from_id, to_id, accepted, created_at) VALUES (?, ?, 1, ?)",
                         [(ids[a], ids[b], stamp(random.uniform(71, 200))) for a, b in pairs])
        for user_id, person in zip(ids, people):
            for text, created_at in person["posts"]:
                post_id = conn.execute("INSERT INTO posts (user_id, text, created_at) VALUES (?, ?, ?)",
                                       (user_id, text, created_at)).lastrowid
                likers = random.sample(friends[user_id], random.randint(0, min(5, len(friends[user_id]))))
                conn.executemany("INSERT INTO post_reactions (post_id, user_id, emoji, created_at) VALUES (?, ?, ?, ?)",
                                 [(post_id, liker, random.choice(["❤️", "❤️", "😂", "🔥"]), created_at) for liker in likers])
        tell_server(conn)
    print(f"Klart: {count} testanvändare med {len(pairs)} vänskaper och {sum(len(p['posts']) for p in people)} inlägg.")


def remove():
    of_test_users = f"(SELECT id FROM users WHERE is_bot = {TEST_USER})"
    with db() as conn:
        count = conn.execute(f"SELECT COUNT(*) FROM users WHERE is_bot = {TEST_USER}").fetchone()[0]
        # Bilder du har lagt till hos dem försvinner samtidigt
        images = conn.execute(f"""
            SELECT c.image FROM comments c JOIN posts ON posts.id = c.post_id WHERE posts.user_id IN {of_test_users}
            UNION ALL SELECT a.image FROM additions a JOIN posts ON posts.id = a.post_id WHERE posts.user_id IN {of_test_users}
            UNION ALL SELECT image FROM messages WHERE from_id IN {of_test_users} OR to_id IN {of_test_users}
        """).fetchall()
        conn.execute(f"DELETE FROM users WHERE is_bot = {TEST_USER}")  # inlägg, vänskaper och chattar följer med
        tell_server(conn)
    delete_images(images)
    print(f"Klart: {count} testanvändare borttagna, med inlägg och chattar.")


def tell_server(conn):
    """En server som är igång ser att siffran ändrats och läser in allt på nytt."""
    conn.execute("INSERT INTO settings (key, value) VALUES ('data_version', ?) "
                 "ON CONFLICT (key) DO UPDATE SET value = excluded.value", (secrets.token_hex(8),))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    choice = sys.argv[1] if len(sys.argv) > 1 else "1000"
    if choice == "bort":
        remove()
    elif choice.isdigit() and 1 <= int(choice) <= 5000:
        add(int(choice))
    else:
        sys.exit(__doc__)
