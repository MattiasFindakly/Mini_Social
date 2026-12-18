# MiniSocial
Litet socialt nätverk (Facebook/Instagram-känsla), vibe codat på en kväll.

- Backend: Python + FastAPI, i main.py (venv i ./venv)
- Frontend: vanlig HTML/CSS/JS i static/, serveras av FastAPI
- Data: SQLite (inbyggt i Python) för konton och inlägg, datastrukturer i minnet för flöde och vänförslag
- Start: uvicorn main:app --reload, testa i webbläsaren på http://localhost:8000 (API:t finns på /docs)
- Committa efter varje steg, när jag testat och sagt att det funkar
- Lösenord ska hashas (bcrypt eller argon2), aldrig sparas som text
- Bottar är regelbaserade (slumpade mallar), ingen extern AI eller API-nyckel
- Bara påhittad data, eget namn och egen design. Lekprojekt, inte för riktiga användare
- Skriv koden åt mig, håll den enkel och kommentera lite
- Gör ett steg i taget och säg hur jag testar det
- Läs PLAN.md för vad som ska byggas och bocka av där när något funkar
