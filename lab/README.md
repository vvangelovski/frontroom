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
names of a real server's containers. If it finds any of these in use it stops, and deletes nothing.

## How to read the numbers

- The people and the site share the processors of one computer, and there's no network between them. A server with
  visitors from outside has other numbers.
- Look at what doesn't depend on the computer first: queries, bytes, requests in an interval, and what has to hold.
- Compare two revisions only on the same computer with nothing else running, several times each. One slow run says nothing.
- `HTTP` is this program asking. `Chromium` is a real browser, where the scripts of the site do the asking.
- A situation stops growing when one in twenty requests takes 10 seconds, when one in twenty fails, when less than 1 GB of
  memory is left, or after 10 minutes. It says so.
