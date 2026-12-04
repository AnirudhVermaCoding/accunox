

Commands:
  python Anirudh_Verma_Assignment_Code.py books --query "security"
  python Anirudh_Verma_Assignment_Code.py serve-scores
  python Anirudh_Verma_Assignment_Code.py scores --url http://127.0.0.1:8765/students
  python Anirudh_Verma_Assignment_Code.py import-users users.csv
"""

import argparse
import csv
import html
import json
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def get_json(url):
    request = Request(url, headers={"User-Agent": "AnirudhVermaAssignment/1.0"})
    with urlopen(request, timeout=15) as response:
        return json.load(response)


def fetch_books(query, limit):
    params = urlencode({"q": query, "fields": "key,title,author_name,first_publish_year", "limit": limit})
    data = get_json("https://openlibrary.org/search.json?" + params)
    books = []
    for item in data.get("docs", []):
        if item.get("key") and item.get("title"):
            books.append((item["key"], item["title"], ", ".join(item.get("author_name") or []), item.get("first_publish_year")))
    return books


def store_books(db_path, books):
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS books (
            work_key TEXT PRIMARY KEY, title TEXT NOT NULL,
            author TEXT NOT NULL, publication_year INTEGER)""")
        db.executemany("""INSERT INTO books VALUES (?, ?, ?, ?)
            ON CONFLICT(work_key) DO UPDATE SET title=excluded.title,
            author=excluded.author, publication_year=excluded.publication_year""", books)
        return db.execute("SELECT title, author, publication_year FROM books ORDER BY title").fetchall()


def process_scores(url, output):
    data = get_json(url)
    students = data.get("students") if isinstance(data, dict) else data
    if not isinstance(students, list) or not students:
        raise ValueError("Expected a nonempty list or a JSON object with a students list")
    rows = []
    for student in students:
        name, score = student["name"], student["score"]
        if not isinstance(name, str) or not name.strip() or isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 100:
            raise ValueError("Each student needs a name and a numeric score from 0 to 100")
        rows.append((name.strip(), float(score)))
    average = sum(score for _, score in rows) / len(rows)
    width, left, bar_max = 760, 165, 530
    height = 100 + 44 * len(rows)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           '<rect width="100%" height="100%" fill="white"/>',
           f'<text x="24" y="30" font-family="Arial" font-size="19">Student scores, average {average:.1f}</text>']
    for index, (name, score) in enumerate(rows):
        y = 60 + 44 * index
        svg.append(f'<text x="24" y="{y+19}" font-family="Arial" font-size="14">{html.escape(name)}</text>')
        svg.append(f'<rect x="{left}" y="{y}" width="{bar_max*score/100:.1f}" height="26" fill="#2667a8"/>')
        svg.append(f'<text x="{left+bar_max+8}" y="{y+19}" font-family="Arial" font-size="14">{score:g}</text>')
    svg.append('</svg>')
    Path(output).write_text("\n".join(svg), encoding="utf-8")
    return rows, average


def import_users(csv_path, db_path):
    with open(csv_path, newline="", encoding="utf-8-sig") as source, closing(sqlite3.connect(db_path)) as db, db:
        reader = csv.DictReader(source)
        if not reader.fieldnames or not {"name", "email"}.issubset(reader.fieldnames):
            raise ValueError("CSV needs name and email columns")
        db.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE)""")
        count = 0
        for row in reader:
            name, email = row["name"].strip(), row["email"].strip().lower()
            if not name or not email or "@" not in email:
                raise ValueError(f"Invalid name or email on CSV line {reader.line_num}")
            db.execute("""INSERT INTO users(name, email) VALUES (?, ?)
                ON CONFLICT(email) DO UPDATE SET name=excluded.name""", (name, email))
            count += 1
        return count


SAMPLE_STUDENTS = {"students": [
    {"name": "Asha", "score": 78}, {"name": "Dev", "score": 92},
    {"name": "Mira", "score": 85}, {"name": "Omar", "score": 65}]}


class ScoreHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/students":
            self.send_error(404)
            return
        body = json.dumps(SAMPLE_STUDENTS).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    books = sub.add_parser("books")
    books.add_argument("--query", default="computer security")
    books.add_argument("--limit", type=int, default=5)
    books.add_argument("--db", default="assignment.sqlite3")
    scores = sub.add_parser("scores")
    scores.add_argument("--url", default="http://127.0.0.1:8765/students")
    scores.add_argument("--output", default="student_scores.svg")
    users = sub.add_parser("import-users")
    users.add_argument("csv")
    users.add_argument("--db", default="assignment.sqlite3")
    sub.add_parser("serve-scores")
    args = parser.parse_args()
    if args.command == "books":
        if args.limit < 1 or args.limit > 100:
            parser.error("--limit must be between 1 and 100")
        for title, author, year in store_books(args.db, fetch_books(args.query, args.limit)):
            print(f"{title} | {author or 'Unknown author'} | {year or 'Unknown year'}")
    elif args.command == "scores":
        rows, average = process_scores(args.url, args.output)
        print(f"Average score: {average:.2f} across {len(rows)} students. Chart: {args.output}")
    elif args.command == "import-users":
        print(f"Imported {import_users(args.csv, args.db)} rows into {args.db}")
    else:
        print("Score API: http://127.0.0.1:8765/students")
        HTTPServer(("127.0.0.1", 8765), ScoreHandler).serve_forever()


if __name__ == "__main__":
    main()
