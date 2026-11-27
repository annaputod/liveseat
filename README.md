# LiveSeat - Billetterie de concert temps reel (TCP + UDP)

| Fonction | Protocole | Pourquoi |
|---|---|---|
| LOGIN, HOLD, BUY, RELEASE, SYNC | TCP | fiable, ordonne : aucune commande perdue |
| Mises a jour live du plan (seq) | UDP | leger, rapide ; le paquet suivant corrige une perte |
| Detection de trou `seq` -> SYNC | UDP + TCP | reconciliation fiable apres perte |

## Lancer
    python3 server/server.py --loss 0.3        # 30% de perte UDP simulee
    python3 client/client.py alice             # terminal 2
    python3 client/client.py bob               # terminal 3
    python3 tests/load_test.py 30              # 30 clients, 1 seul gagnant

## Wireshark
    tcp.port == 5000        (handshake SYN/SYN-ACK/ACK + commandes JSON)
    udp && !(tcp)           (datagrammes de diffusion, champ seq)
Capturer sur l'interface loopback (lo / Npcap Loopback Adapter).
