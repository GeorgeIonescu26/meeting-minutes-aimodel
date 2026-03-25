"""
Load test pentru Meeting Minutes Service.
Trimite fisiere audio si masoara timpul de procesare.

Utilizare:
  python load_test.py <fisier_audio> [sedinta_id] [url_api]

Exemple:
  python load_test.py test.mp3
  python load_test.py test.mp3 sedinta-001
  python load_test.py test.mp3 sedinta-001 http://localhost:8010/sedinta/proceseaza

Test cu mai multe fisiere (simuleaza mai multe telefoane):
  python load_test.py test1.mp3 test2.mp3
"""

import sys
import time
import requests
from pathlib import Path

API_URL = "http://localhost:8010/sedinta/proceseaza"


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    # Collect audio files (all args that look like files)
    audio_files = []
    sedinta_id = "test-001"
    api_url = API_URL

    for arg in sys.argv[1:]:
        p = Path(arg)
        if p.exists() and p.is_file():
            audio_files.append(p)
        elif arg.startswith("http"):
            api_url = arg
        else:
            sedinta_id = arg

    if not audio_files:
        print("Niciun fisier audio gasit!")
        sys.exit(1)

    total_size = sum(f.stat().st_size for f in audio_files)
    print(f"=== Meeting Minutes Test ===")
    print(f"Fisiere:    {[f.name for f in audio_files]}")
    print(f"Total:      {total_size / 1024 / 1024:.1f} MB")
    print(f"Sedinta ID: {sedinta_id}")
    print(f"API:        {api_url}")
    print(f"{'=' * 50}")

    # Prepare multipart upload
    files = [("files", (f.name, open(f, "rb"))) for f in audio_files]
    data = {"sedinta_id": sedinta_id}

    start = time.time()
    try:
        resp = requests.post(api_url, files=files, data=data, timeout=3600)
        elapsed = time.time() - start

        print(f"\nStatus: {resp.status_code}")
        print(f"Timp:   {elapsed:.1f}s")

        if resp.status_code == 200:
            result = resp.json()
            sedinta = result.get("sedinta", "")
            minuta = result.get("minuta", "")
            vorbitori = result.get("vorbitori", [])

            print(f"\n--- SEDINTA ({len(sedinta)} chars) ---")
            print(sedinta[:500] + ("..." if len(sedinta) > 500 else ""))

            print(f"\n--- MINUTA ({len(minuta)} chars) ---")
            print(minuta[:500] + ("..." if len(minuta) > 500 else ""))

            print(f"\nVorbitori: {vorbitori}")
            print(f"Data: {result.get('data')}")
        else:
            print(f"Eroare: {resp.text}")
    except Exception as e:
        elapsed = time.time() - start
        print(f"EROARE: {e} ({elapsed:.1f}s)")
    finally:
        for _, (_, fh) in files:
            fh.close()


if __name__ == "__main__":
    main()
