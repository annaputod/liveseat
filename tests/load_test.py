"""N clients want the same seat : only one can win (garantie TCP + serveur).

chaque client doit garder sa connexion TCP ouverte jusqu'a ce qu'ils aient recu leur reponse. Sinon, le gagnant qui se deconnecte libere son siege
(release_user) et un autre client peut le prendre.
"""
import json, socket, threading, sys

N = int(sys.argv[1]) if len(sys.argv) > 1 else 30
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 5000
results, lock = [], threading.Lock()
start = threading.Barrier(N)   # tous envoient HOLD en meme temps
done = threading.Barrier(N)    # personne ne se deconnecte avant la fin


def worker(i):
    s = socket.create_connection(("127.0.0.1", PORT)); f = s.makefile("r")
    req = lambda o: (s.sendall((json.dumps(o) + "\n").encode()), json.loads(f.readline()))[1]
    req({"cmd": "LOGIN", "user": f"u{i}", "udp_port": 40000 + i})
    start.wait()
    r = req({"cmd": "HOLD", "seat": "E5"})
    with lock: results.append((i, r))
    done.wait()        # <-- garde la connexion ouverte jusqu'a la fin du test
    s.close()


ts = [threading.Thread(target=worker, args=(i,)) for i in range(N)]
[t.start() for t in ts]; [t.join() for t in ts]
wins = [i for i, r in results if r["status"] == "OK"]
print(f"{N} clients -> {len(wins)} winner(s): {wins}")
assert len(wins) == 1, "DOUBLE RESERVATION !"
print("OK : there are no double reservation")