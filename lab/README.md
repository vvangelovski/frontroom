# The lab

Programs that put many people on a site at once, or take a part of it away, and look what happens. They aren't in the
package. **They only talk to servers that they made themselves**, on this computer, with made-up data, and delete them
afterwards. There's no way to give them the address of a site.

It takes Linux, the programs of PostgreSQL (`apt install postgresql`), and:

```sh
pip install -e ".[demo]" gunicorn psycopg[binary] whitenoise redis playwright build
```

| Program | Answers | Takes |
| --- | --- | --- |
| `python lab/measure.py` | What do 5 to 10 people at once do to it, and does anything get sold twice? | 3 minutes |
| `python lab/measure.py --profile capacity --workers 4` | The same with up to 500 people, or 100,000 records | 10 minutes, and all processors |
| `python lab/limits.py` | Is the limit on public forms strict? | 1 minute |
| `python lab/drills.py` | What if a process, the database, the cache or the network goes? | 2 minutes |
| `python lab/stack.py` | What if a release breaks, a backup is damaged, or the server is gone? With the real files of `frontroom-deploy` | 15 minutes, and Docker or Podman |

Each writes what it saw to a file in `lab-results/`, and ends with an error if something was sold twice, lost, or not as it
says. **How long something took is never an error.** It depends on the computer.

`limits.py`, `measure.py` and `drills.py` can run beside other work. `stack.py` needs the ports 80, 443 and 8000 and uses the
names of a real server's containers. If it finds any of these in use it stops, and deletes nothing. It says little about a
real server: there's no firewall, no systemd, no ssh, no other computer for the backups, and hardly any data.
[What was tried](../src/frontroom/.agents/skills/frontroom-deploy/references/tried.md) has its results.

## How to read the numbers

- The people and the site share the processors of one computer, and there's no network between them. A server with
  visitors from outside has other numbers.
- Look at what doesn't depend on the computer first: queries, bytes, requests in an interval, and what has to hold.
- Compare two revisions only on the same computer with nothing else running, several times each. One slow run says nothing.
- `HTTP` is this program asking. `Chromium` is a real browser, where the scripts of the site do the asking.
- A situation stops growing when one in twenty requests takes 10 seconds, when one in twenty fails, when less than 1 GB of
  memory is left, or after 10 minutes. It says so.

## What we saw

On 2026-12-28, once: four processors at 2.1 GHz, shared by everything, PostgreSQL 16 with the settings that it comes with,
`DatabaseCache`, Django 6.1.4, four processes with four threads each. **Not a promise of what your server can do.**

| Situation | Largest size | Held | Also |
| --- | --- | --- | --- |
| A restaurant sends its orders, everybody presses twice | 100 guests at one moment | One order for each | Half were sent within 0.6 s, 95 in 100 within 0.9 s |
| The event's page stays open | 500 pages, every 15 s | Each had the change within 15 s | 33 requests a second, half a processor, 6 KB each |
| The restaurant's page stays open | 500 pages, every 4 s | Each had it within 4.7 s | 150 requests a second, 1.8 processors. Most are 0.4 KB: "nothing new" |
| The last ticket | 50 people at one moment, 10 times | One sold each time | 95 in 100 had their answer within 0.7 s |
| Search in a directory | 100,000 entries | | One entry found in 65 ms. **"Everything" is a page of 17 MB that takes 13 s**: the example shows all that it finds |
| The same stylist for times that overlap | 10 people at one moment, 10,000 bookings before | Nobody booked twice | As fast as with 1,000 |

In Chromium, with three open pages and one change, a page of the event asked 0.9 times in 15 seconds and one of the
restaurant 1.7 times in 4, so about as often as the program that asks by HTTP.
The number of queries didn't grow with the number of people, records or bookings in any of them.
