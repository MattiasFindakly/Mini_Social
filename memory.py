"""Flöde och vänförslag räknas ut med datastrukturer i minnet."""
import heapq
import threading
from bisect import insort
from collections import Counter, defaultdict
from itertools import islice

from core import db, friend_status

INTERESTS = ["Mat", "Fika", "Gaming", "Träning", "Musik", "Film", "Djur",
             "Resor", "Mode", "Böcker", "Foto", "Natur", "Teknik", "Politik"]


class Memory:
    """Vänskaper, inlägg och intressen, hållet i minnet.

    Läses från databasen när servern startar och uppdateras efter varje ändring.
    """

    def __init__(self):
        self.lock = threading.Lock()     # flera anrop kan pågå samtidigt
        self.friends = defaultdict(set)  # person -> vänner
        self.posts = defaultdict(list)   # person -> egna inlägg som (tid, id), äldst först
        self.interests = {}              # person -> intressen
        self.members = defaultdict(set)  # intresse -> personer

    def load(self):
        with db() as conn, self.lock:
            self.friends.clear()
            self.posts.clear()
            self.interests.clear()
            self.members.clear()
            for row in conn.execute("SELECT id, interests FROM users"):
                self._set_interests(row["id"], row["interests"])
            for row in conn.execute("SELECT from_id, to_id FROM friendships WHERE accepted"):
                self.friends[row["from_id"]].add(row["to_id"])
                self.friends[row["to_id"]].add(row["from_id"])
            for row in conn.execute("SELECT id, user_id, created_at FROM posts ORDER BY created_at, id"):
                self.posts[row["user_id"]].append((row["created_at"], row["id"]))

    def add_post(self, user_id, post_id):
        with self.lock, db() as conn:
            row = conn.execute("SELECT created_at FROM posts WHERE id = ?", (post_id,)).fetchone()
            if row:
                insort(self.posts[user_id], (row["created_at"], post_id))

    def remove_post(self, user_id, post_id):
        with self.lock:
            self.posts[user_id] = [post for post in self.posts[user_id] if post[1] != post_id]

    def sync_friends(self, a, b):
        """Läser av databasen, så att minnet blir rätt även om två ändringar sker samtidigt."""
        with self.lock, db() as conn:
            change = set.add if friend_status(conn, a, b) == "friends" else set.discard
            change(self.friends[a], b)
            change(self.friends[b], a)

    def _set_interests(self, user_id, text):  # anroparen håller låset
        for interest in self.interests.pop(user_id, ()):
            self.members[interest].discard(user_id)
        self.interests[user_id] = set(filter(None, text.split(",")))
        for interest in self.interests[user_id]:
            self.members[interest].add(user_id)

    def sync_interests(self, user_id):
        with self.lock, db() as conn:
            row = conn.execute("SELECT interests FROM users WHERE id = ?", (user_id,)).fetchone()
            self._set_interests(user_id, row["interests"])

    def suggestions(self, user_id, skip, limit):
        """[(person, antal gemensamma vänner, gemensamma intressen)], bäst först.

        Flest gemensamma vänner väger tyngst, sedan flest gemensamma intressen.
        """
        with self.lock:
            mutual = Counter(other for friend in self.friends.get(user_id, ())
                             for other in self.friends.get(friend, ()))
            mine = self.interests.get(user_id, set())
            shared = Counter(other for interest in mine for other in self.members[interest])
            candidates = (mutual.keys() | shared.keys()) - skip
            best = heapq.nlargest(limit, candidates, key=lambda p: (mutual[p], shared[p], p))
            return [(p, mutual[p], [i for i in INTERESTS if i in mine and i in self.interests.get(p, ())])
                    for p in best]

    def circle(self, user_id):
        """Du själv och dina vänner."""
        with self.lock:
            return {user_id, *self.friends.get(user_id, ())}

    def feed(self, user_id, before, limit):
        """Id för de nyaste inläggen från dig och dina vänner. before = (tid, id)."""
        people = self.circle(user_id)
        with self.lock:
            # Varje persons lista är redan sorterad, så de behöver bara flätas ihop
            newest_first = heapq.merge(*(reversed(self.posts.get(p, [])) for p in people), reverse=True)
            if before:
                newest_first = (post for post in newest_first if post < before)
            return [post_id for _, post_id in islice(newest_first, limit)]


memory = Memory()
