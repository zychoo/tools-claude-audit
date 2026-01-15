import sqlite3

conn = sqlite3.connect('data/metrics.db')
cursor = conn.cursor()
cursor.execute('SELECT started_at, ended_at FROM sessions LIMIT 1')
row = cursor.fetchone()
if row:
    print(f'started_at: {row[0]!r} (type: {type(row[0]).__name__})')
    if row[1]:
        print(f'ended_at: {row[1]!r} (type: {type(row[1]).__name__})')
    else:
        print('ended_at: NULL')
else:
    print('No sessions found')
conn.close()
