"""Prompturi LLM pentru fuzionarea transcrierilor și generarea minutei."""

FUZIONARE_SINGLE = """Ești un asistent specializat în procesarea transcrierilor de ședințe în limba română.

Ai primit o transcriere brută a unei ședințe realizată cu Whisper (speech-to-text) și informații despre diarizare (cine vorbește când).

TRANSCRIERE BRUTĂ:
{transcriere}

DIARIZARE (segmente cu vorbitori):
{diarizare}

SARCINA TA:
1. Combină transcrierea cu informațiile de diarizare pentru a atribui fiecare parte de text vorbitorului corect.
2. Corectează eventualele erori de transcriere evidente (cuvinte greșite, repetiții inutile).
3. Formatează textul curat cu vorbitorii indicați.

{participanti_info}

Returnează DOAR transcrierea corectată și formatată, fără explicații suplimentare. Format:
SPEAKER_00: text...
SPEAKER_01: text...
"""

FUZIONARE_MULTI = """Ești un asistent specializat în procesarea transcrierilor de ședințe în limba română.

Ai primit {numar_transcrieri} transcrieri ale ACELEIAȘI ședințe, fiecare de la un microfon/telefon diferit. De asemenea, ai informații de diarizare (cine vorbește când).

{transcrieri_text}

DIARIZARE (segmente cu vorbitori):
{diarizare}

SARCINA TA:
1. Compară cele {numar_transcrieri} transcrieri și generează O SINGURĂ transcriere definitivă, corectă și completă.
2. Folosește cross-referencing între surse: dacă un cuvânt e neclar într-o transcriere dar clar în alta, folosește varianta corectă.
3. Combină cu informațiile de diarizare pentru a atribui fiecare parte de text vorbitorului corect.
4. Corectează eventualele erori de transcriere evidente.

{participanti_info}

Returnează DOAR transcrierea definitivă formatată, fără explicații suplimentare. Format:
SPEAKER_00: text...
SPEAKER_01: text...
"""

GENERARE_MINUTA = """Ești un asistent specializat în generarea de minute de ședință în limba română.

Ai primit transcrierea completă a unei ședințe cu vorbitorii identificați:

{sedinta}

SARCINA TA:
Generează minuta ședinței în format text structurat. Include:

1. TITLU (dacă se poate deduce din context)
2. DATA (dacă e menționată)
3. PARTICIPANȚI (listează vorbitorii, folosind numele dacă sunt cunoscute)
4. SUMAR EXECUTIV (2-3 propoziții)
5. SUBIECTE DISCUTATE:
   - Pentru fiecare subiect: titlu, ce s-a discutat, decizii luate, acțiuni stabilite (cu responsabil și termen dacă e menționat)
6. CONCLUZII
7. URMĂTOAREA ȘEDINȚĂ (dacă e menționată)

Scrie minuta clar și concis, în limba română. Nu inventa informații care nu sunt în transcriere.
Returnează DOAR minuta, fără explicații suplimentare.
"""
