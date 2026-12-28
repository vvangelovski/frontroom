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
| Search in a directory | 100,000 entries | 25 at a time, and from page to page each entry once | "Everything" in 0.06 s and 11 KB, its last page in 0.13 s, one entry in 0.06 s. [Before that](#the-directory-before-and-after) it was 12 s and 30 MB |
| The same stylist for times that overlap | 10 people at one moment, 10,000 bookings before | Nobody booked twice | As fast as with 1,000 |

In Chromium, with three open pages and one change, a page of the event asked 0.9 times in 15 seconds and one of the
restaurant 1.7 times in 4, so about as often as the program that asks by HTTP.
The number of queries didn't grow with the number of people, records or bookings in any of them.

### The directory, before and after

The same computer and program on the same day, after the run above, with four processes and nothing else running. "Before" is
b45b525. Every entry has a place on the map here, so its pages are larger than the 17 MB of the first run, where hardly any had.
Middle values, 30 requests for one entry and 8 for the others (4 for everything, before, with 100,000):

| Entries | Search | Found | On the page | Bytes | Queries | Time |
| --- | --- | --- | --- | --- | --- | --- |
| 10,000 | one entry | 1 | 1 → 1 | 3,094 → 3,142 | 9 → 9 | 23 ms → 22 ms |
| 10,000 | a word that many have | 1,885 | 1,885 → 25 | 554,230 → 10,869 | 9 → 10 | 172 ms → 33 ms |
| 10,000 | everything | 9,999 | 9,999 → 25 | 2,924,809 → 11,037 | 9 → 10 | 1.0 s → 24 ms |
| 10,000 | everything, last page | 9,999 | 24 | 10,406 | 10 | 29 ms |
| 100,000 | one entry | 1 | 1 → 1 | 3,099 → 3,147 | 9 → 9 | 50 ms → 59 ms |
| 100,000 | a word that many have | 18,912 | 18,912 → 25 | 5,631,344 → 10,976 | 9 → 10 | 2.1 s → 115 ms |
| 100,000 | everything | 99,999 | 99,999 → 25 | 29,722,826 → 11,108 | 9 → 10 | 11.8 s → 57 ms |
| 100,000 | everything, last page | 99,999 | 24 | 10,555 | 10 | 126 ms |

Queries are the same with 1,000 entries and with 100,000. The one more counts what was found, and is left out when it fits on
one page. With 100,000 entries PostgreSQL still looks at each of them, for the last page as well as for one entry: an index
would help a real directory of that size, and the example has none.

```sh
python lab/measure.py search --profile capacity --workers 4    # A minute
```
