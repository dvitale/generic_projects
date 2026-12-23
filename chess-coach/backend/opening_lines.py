"""Opening lines of the player's repertoire: drills against Maia from the end of a line, and line review, where the
player plays the book moves of one side and the opponent picks among the lines of the family."""
import json
import random
import uuid
from datetime import datetime, timedelta
from functools import lru_cache

import chess
from fastapi import HTTPException
from pydantic import BaseModel, Field

from . import openings
from . import training_schedule

# Lines as SAN from the standard start. The name is Lichess's (lichess-org/chess-openings, CC0) when the final position
# has one; otherwise the fallback given here. The selection follows the Maia Chess drill catalogue for these families,
# plus the lines that come back in the player's games (Damiano, Paris Defense, Valencian, ...). The Ruy Lopez is not in
# that catalogue: its lines are the main replies to 3.Bb5 and the main lines after 3...a6 and 3...Nf6. Neither is the
# Colle-Zukertort: White's b3/Bb2/Ne5 plan against ...e6 and ...c5, and the replies that avoid it from move 3.
FAMILIES = [
    {'id': 'italiana', 'name': 'Partita italiana', 'prefix': 'Italian Game: ', 'root': 'e4 e5 Nf3 Nc6 Bc4',
     'description': 'Il Bianco sviluppa l’alfiere in c4 contro f7 e arrocca presto: gioco aperto, dove contano tempi e sicurezza del re.',
     'lines': [
         ('giuoco-piano', 'e4 e5 Nf3 Nc6 Bc4 Bc5', None),
         ('pianissimo', 'e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d3', None),
         ('center-attack', 'e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d4', None),
         ('evans', 'e4 e5 Nf3 Nc6 Bc4 Bc5 b4', None),
         ('two-knights', 'e4 e5 Nf3 Nc6 Bc4 Nf6', None),
         ('modern-bishop', 'e4 e5 Nf3 Nc6 Bc4 Nf6 d3', None),
         ('knight-attack', 'e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5', None),
         ('fried-liver', 'e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5 d5 exd5 Nxd5 Nxf7', None),
         ('polerio', 'e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5 d5 exd5 Na5', None),
         ('traxler', 'e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5 Bc5', None),
         ('hungarian', 'e4 e5 Nf3 Nc6 Bc4 Be7', None),
         ('paris', 'e4 e5 Nf3 Nc6 Bc4 d6', None),
         ('anti-fried-liver', 'e4 e5 Nf3 Nc6 Bc4 h6', None)]},
    {'id': 'scandinava', 'name': 'Difesa scandinava', 'prefix': 'Scandinavian Defense: ', 'root': 'e4 d5',
     'description': 'Il Nero attacca subito e4: dopo 2.exd5 riprende di donna o di cavallo, e il Bianco guadagna tempi attaccando la donna.',
     'lines': [
         ('main-line', 'e4 d5 exd5 Qxd5 Nc3 Qa5', None),
         ('main-line-nf6', 'e4 d5 exd5 Qxd5 Nc3 Qa5 d4 Nf6 Nf3', 'Main Line, 4.d4 Nf6 5.Nf3'),
         ('valencian', 'e4 d5 exd5 Qxd5 Nc3 Qd8', None),
         ('gubinsky-melts', 'e4 d5 exd5 Qxd5 Nc3 Qd6', None),
         ('modern', 'e4 d5 exd5 Nf6', None),
         ('marshall', 'e4 d5 exd5 Nf6 d4 Nxd5', None),
         ('portuguese', 'e4 d5 exd5 Nf6 d4 Bg4', None),
         ('icelandic', 'e4 d5 exd5 Nf6 c4 e6', None)]},
    {'id': 'russa', 'name': 'Difesa russa (Petroff)', 'prefix': "Petrov's Defense: ", 'root': 'e4 e5 Nf3 Nf6',
     'description': 'Il Nero contrattacca e4 invece di difendere e5: attento alla copia simmetrica 3…Cxe4, che perde materiale dopo 4.De2.',
     'lines': [
         ('classical-attack', 'e4 e5 Nf3 Nf6 Nxe5 d6 Nf3 Nxe4 d4', None),
         ('damiano', 'e4 e5 Nf3 Nf6 Nxe5 Nxe4', None),
         ('damiano-qe2', 'e4 e5 Nf3 Nf6 Nxe5 Nxe4 Qe2 Qe7 Qxe4 d6 d4', 'Damiano Variation, 4.Qe2'),
         ('stafford', 'e4 e5 Nf3 Nf6 Nxe5 Nc6', None),
         ('stafford-accepted', 'e4 e5 Nf3 Nf6 Nxe5 Nc6 Nxc6 dxc6 d3', 'Stafford Gambit Accepted, 5.d3'),
         ('cochrane', 'e4 e5 Nf3 Nf6 Nxe5 d6 Nxf7', None),
         ('three-knights', 'e4 e5 Nf3 Nf6 Nc3', None)]},
    {'id': 'london', 'name': 'Sistema London', 'prefix': '', 'root': 'd4',
     'description': 'Il Bianco porta presto l’alfiere in f4 e costruisce e3, c3 e Cf3: uno schema che si gioca quasi contro ogni difesa.',
     'lines': [
         ('accelerated', 'd4 d5 Bf4', None),
         ('main-line', 'd4 d5 Bf4 Nf6 e3', 'London System, 3.e3'),
         ('nf3', 'd4 d5 Bf4 Nf6 Nf3', None),
         ('steinitz', 'd4 d5 Bf4 c5', None),
         ('jobava', 'd4 d5 Nc3 Nf6 Bf4', None),
         ('indian-accelerated', 'd4 Nf6 Bf4', None),
         ('indian-e6', 'd4 Nf6 Nf3 e6 Bf4', None),
         ('indian-g6', 'd4 Nf6 Nf3 g6 Bf4', None)]},
    {'id': 'siciliana', 'name': 'Difesa siciliana', 'prefix': 'Sicilian Defense: ', 'root': 'e4 c5',
     'description': 'Il Nero lotta per il centro dal lato di donna: gioco asimmetrico, in cui il Bianco sceglie fra la Siciliana aperta e i sistemi anti-siciliani.',
     'lines': [
         ('open', 'e4 c5 Nf3 d6 d4 cxd4 Nxd4', 'Open Sicilian'),
         ('najdorf', 'e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6', None),
         ('dragon', 'e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 g6', None),
         ('classical', 'e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 Nc6', None),
         ('scheveningen', 'e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 e6', None),
         ('moscow', 'e4 c5 Nf3 d6 Bb5+', None),
         ('accelerated-dragon', 'e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 g6', None),
         ('sveshnikov', 'e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 Nf6 Nc3 e5', 'Sveshnikov (Lasker-Pelikan) Variation'),
         ('rossolimo', 'e4 c5 Nf3 Nc6 Bb5', None),
         ('taimanov', 'e4 c5 Nf3 e6 d4 cxd4 Nxd4 Nc6', None),
         ('kan', 'e4 c5 Nf3 e6 d4 cxd4 Nxd4 a6', None),
         ('alapin', 'e4 c5 c3', None),
         ('closed', 'e4 c5 Nc3', 'Closed Sicilian'),
         ('grand-prix', 'e4 c5 Nc3 Nc6 f4', None),
         ('smith-morra', 'e4 c5 d4 cxd4 c3', None),
         ('wing-gambit', 'e4 c5 b4', None)]},
    {'id': 'caro-kann', 'name': 'Difesa Caro-Kann', 'prefix': 'Caro-Kann Defense: ', 'root': 'e4 c6',
     'description': 'Il Nero prepara …d5 con il pedone c6 a sostegno: struttura solida, in cui spesso l’alfiere campochiaro esce prima di …e6.',
     'lines': [
         ('classical', 'e4 c6 d4 d5 Nc3 dxe4 Nxe4 Bf5', None),
         ('tartakower', 'e4 c6 d4 d5 Nc3 dxe4 Nxe4 Nf6 Nxf6+ exf6', None),
         ('advance', 'e4 c6 d4 d5 e5', None),
         ('advance-bf5', 'e4 c6 d4 d5 e5 Bf5', 'Advance Variation, 3…Bf5'),
         ('exchange', 'e4 c6 d4 d5 exd5', None),
         ('panov', 'e4 c6 d4 d5 exd5 cxd5 c4', None),
         ('fantasy', 'e4 c6 d4 d5 f3', 'Fantasy (Maróczy) Variation'),
         ('two-knights', 'e4 c6 Nc3 d5 Nf3', None)]},
    {'id': 'gambetto-donna', 'name': 'Gambetto di donna', 'prefix': '', 'root': 'd4 d5 c4',
     'description': 'Il Bianco offre il pedone c4 per allontanare d5 dal centro; il Nero può prenderlo, rifiutarlo con …e6 o sostenerlo con …c6.',
     'lines': [
         ('declined', 'd4 d5 c4 e6 Nc3 Nf6', None),
         ('accepted', 'd4 d5 c4 dxc4', None),
         ('slav', 'd4 d5 c4 c6', None)]},
    {'id': 'spagnola', 'name': 'Partita spagnola', 'prefix': 'Ruy Lopez: ', 'root': 'e4 e5 Nf3 Nc6 Bb5',
     'description': 'Il Bianco attacca il cavallo che difende e5: pressione lenta sul centro, in cui il Nero sceglie fra 3…a6, la Berlinese e le difese meno comuni.',
     'lines': [
         ('morphy', 'e4 e5 Nf3 Nc6 Bb5 a6', None),
         ('closed', 'e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7', None),
         ('closed-main', 'e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O h3', 'Closed, 9.h3'),
         ('marshall', 'e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 O-O c3 d5', None),
         ('anti-marshall', 'e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 O-O a4', None),
         ('open', 'e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Nxe4', None),
         ('open-main', 'e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Nxe4 d4 b5 Bb3 d5 dxe5 Be6', None),
         ('arkhangelsk', 'e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O b5 Bb3 Bb7', None),
         ('modern-steinitz', 'e4 e5 Nf3 Nc6 Bb5 a6 Ba4 d6', None),
         ('exchange', 'e4 e5 Nf3 Nc6 Bb5 a6 Bxc6 dxc6 O-O', None),
         ('berlin', 'e4 e5 Nf3 Nc6 Bb5 Nf6', None),
         ('berlin-wall', 'e4 e5 Nf3 Nc6 Bb5 Nf6 O-O Nxe4 d4 Nd6 Bxc6 dxc6 dxe5 Nf5 Qxd8+ Kxd8', 'Berlin Defense, Berlin Wall'),
         ('anti-berlin', 'e4 e5 Nf3 Nc6 Bb5 Nf6 d3', None),
         ('classical', 'e4 e5 Nf3 Nc6 Bb5 Bc5', None),
         ('schliemann', 'e4 e5 Nf3 Nc6 Bb5 f5', None),
         ('steinitz', 'e4 e5 Nf3 Nc6 Bb5 d6', None),
         ('bird', 'e4 e5 Nf3 Nc6 Bb5 Nd4', None)]},
    {'id': 'zukertort', 'name': 'Colle-Zukertort', 'prefix': "Queen's Pawn Game: ", 'root': 'd4 d5 Nf3 Nf6 e3',
     'description': 'Il Bianco gioca d4, Cf3, e3, Ad3, b3 e Ab2, poi arrocca e porta il cavallo in e5: uno schema fisso con l’attacco sul re, che il Nero può evitare presto.',
     'lines': [
         ('b3', 'd4 d5 Nf3 Nf6 e3 e6 Bd3 c5 b3', 'Colle-Zukertort, 5.b3'),
         ('main-qe7', 'd4 d5 Nf3 Nf6 e3 e6 Bd3 c5 b3 Nc6 O-O Bd6 Bb2 O-O Nbd2 Qe7 Ne5 cxd4 exd4 Ba3 Bxa3 Qxa3 c3', 'Colle-Zukertort, 8...Qe7 9.Ne5'),
         ('main-b6', 'd4 d5 Nf3 Nf6 e3 e6 Bd3 c5 b3 Nc6 O-O Bd6 Bb2 O-O Nbd2 b6 Ne5 Bb7 f4 cxd4 exd4 Nb4 Be2', 'Colle-Zukertort, 8...b6 10.f4'),
         ('cxd4', 'd4 d5 Nf3 Nf6 e3 e6 Bd3 c5 b3 Nc6 O-O Bd6 Bb2 O-O Nbd2 cxd4 exd4 b6 a3 Bb7 Qe2 Rc8 Ne5', 'Colle-Zukertort, 8...cxd4'),
         ('symmetrical', 'd4 d5 Nf3 Nf6 e3 e6 Bd3 c5 b3 b6 O-O Bb7 Bb2 Be7 Nbd2 O-O Ne5 Nc6 f4 Nb4 Be2 cxd4 Bxd4', 'Colle-Zukertort, Symmetrical'),
         ('nbd2', 'd4 d5 Nf3 Nf6 e3 e6 Nbd2 c5 b3 cxd4 exd4 Bd6 Bd3 O-O O-O b6 Qe2 a5 a4 Qc7 Bb2 Ba6 Bxa6', 'Zukertort Variation, 5...cxd4'),
         ('c5', 'd4 d5 Nf3 Nf6 e3 c5 Nbd2 e6 b3 b6 Bb2 Be7 Bd3 O-O O-O Bb7 Ne5 Qc7 Qe2 a5 a4 Nc6 Nxc6', 'Colle System, 3...c5'),
         ('anti-colle', 'd4 d5 Nf3 Nf6 e3 Bf5', None),
         ('anti-colle-bd3', 'd4 d5 Nf3 Nf6 e3 Bf5 Bd3 e6 Bxf5 exf5 O-O c6 b3 Nbd7 Bb2 Ne4 Ne5 Bd6 Nbd2 Qe7 Nxd7 Qxd7 Nxe4', 'Colle System, Anti-Colle, 4.Bd3'),
         ('bg4', 'd4 d5 Nf3 Nf6 e3 Bg4 Nbd2 e6 b3 Bb4 Bd3 Ne4 O-O f5 c4 c6 Qc2 Nd7 Ne5 Nxe5 dxe5 O-O f3', 'Colle System, 3...Bg4'),
         ('c6', 'd4 d5 Nf3 Nf6 e3 c6 Bd3 Bg4 Nbd2 Nbd7 O-O e5 dxe5 Nxe5 b3 Nxd3 cxd3 Bd6 Bb2 O-O h3 Bh5 Qc2', 'Colle System, 3...c6'),
         ('grunfeld', 'd4 d5 Nf3 Nf6 e3 g6 Nbd2 Bg7 Bd3 O-O O-O c5 b3 cxd4 exd4 Nc6 Bb2 Nh5 Ne5 Nb4 Ndf3 Nxd3 Nxd3', 'Colle System, Grünfeld Formation')],
     # Plans and ideas are written from Stockfish's main lines at the end of each line; the numbers quoted are its
     # evaluations from White's side (moves at depth 20, final positions at depth 22). See docs/aperture.md.
     'plan': [
         'Schema: d4, Cf3, e3, Ad3, b3, Ab2, O-O e Cbd2, nello stesso ordine contro …e6 e …c5.',
         'Piano del Bianco: Ce5, poi f4 per sostenerlo; torre in f3 e h3, oppure donna verso h5, con l’alfiere d3 che punta su h7.',
         'Quando il centro si apre (dxc5, c4, oppure …cxd4 exd4 seguito da c4) si libera la diagonale dell’alfiere b2.',
         'Contro …Cb4, che vuole cambiare l’alfiere d3, gioca a3 prima che arrivi, oppure Ae2 per tenerlo.',
         'Contro le altre risposte (…Af5, …Ag4, …c6, …c5, …g6) si gioca lo stesso schema, una mossa alla volta: ognuna costa al massimo 0,5 rispetto alla mossa migliore di Stockfish, ma i costi si sommano e alcune linee finiscono intorno a −0,5.',
         'Col Nero: …Cb4 e …Aa3 cambiano i pezzi che attaccano, …cxd4 apre la colonna c, e uscire con l’alfiere prima di …e6 (…Af5, …Ag4) toglie al Bianco l’attacco su h7.'],
     'ideas': {
         'main-qe7': 'Il cambio degli alfieri campo scuro dopo …Aa3 non costa nulla al Bianco: Stockfish valuta quasi uguali 11.Axa3 (+0,33) e 11.Dc1 (+0,31), che lo evita. Dopo 12.c3 il cavallo e5 resta saldo: il Bianco continua con Te1 e Cdf3, oppure con f4 e g4 contro il re.',
         'main-b6': 'Con 10.f4 il cavallo e5 è sostenuto da un pedone, ma dopo …cxd4 exd4 il cavallo nero va in b4 contro l’alfiere d3: 12.Ae2 lo conserva. Se il cavallo torna in c6, l’alfiere torna in d3 e le mosse si ripetono (prima linea di Stockfish, 0,00); per giocare per vincere il Bianco toglie b4 al cavallo con c3.',
         'cxd4': 'Dopo …cxd4 exd4 la colonna c è del Nero e il Bianco ha la casa e5: il cavallo ci resta, e il Bianco prepara f4, Tae1 e g4 contro il re; c3 chiude la colonna c e sostiene d4.',
         'symmetrical': 'Il Nero copia lo schema con …b6 e …Ab7 e sfrutta la casa b4: dopo 10.f4 Cb4 11.Ae2 cxd4 12.Axd4 è lui a stare un po’ meglio (−0,15). Alla mossa 10 Stockfish preferisce di poco 10.Cxc6 (+0,11) o 10.a3 (+0,05), che toglie b4 al cavallo, a 10.f4 (−0,06).',
         'nbd2': 'Con 4.Cbd2 prima di Ad3 il Bianco arriva allo stesso schema, ma il Nero cambia subito in d4: dopo 5…cxd4 6.exd4 il Bianco ha di nuovo il pedone d4 e la casa e5. La linea finisce col cambio degli alfieri campochiaro (12.Axa6); dopo la ripresa il piano è c4, contro il pedone d5.',
         'c5': 'Contro 3…c5 lo schema resta tutto: 4.Cbd2, b3, Ab2, Ad3, arrocco e 9.Ce5, sempre entro 0,2 dalla mossa migliore di Stockfish (4.Cbd2 +0,01, 4.c4 +0,21). Dopo …Dc7 il Bianco gioca De2 e a4, poi cambia il cavallo in c6; la posizione finale è pari (+0,09).',
         'anti-colle-bd3': 'Il Nero sviluppa l’alfiere in f5 prima di …e6, e 4.Ad3 lo cambia: lo schema perde l’alfiere che punta su h7, ma il resto si gioca uguale (arrocco, b3, Ab2, Ce5, Cbd2). Qui Ce5 costa più del solito (9.Ce5 −0,32, 9.c4 −0,05), perché il cavallo nero in d7 lo contrasta: il Bianco finisce per cambiare in d7 e poi in e4 (−0,32).',
         'bg4': 'Contro 3…Ag4 lo schema costa più che altrove: 5.b3 vale −0,23 e 5.h3 +0,10. Dopo …Ab4, …Ce4 e …f5 il Nero tiene e4 con un pedone; il Bianco completa con Ad3 e arrocco, poi gioca c4, Dc2 e Ce5. È la posizione finale più difficile della famiglia (−0,63).',
         'c6': 'Contro 3…c6 e 4…Ag4 il Nero libera il gioco con …e5: 6.O-O vale −0,18 (6.h3 +0,05), poi 6…e5 libera il gioco nero e il cambio in d3 lascia al Nero la coppia degli alfieri. Lo schema si completa con b3 e Ab2; la posizione finale è −0,49.',
         'grunfeld': 'Contro …g6 e …Ag7 l’alfiere b2 si scontra con quello in g7 e non c’è attacco su h7. Lo schema si gioca lo stesso (Cbd2, Ad3, arrocco, b3, Ab2, Ce5), ma all’inizio 4.c4 varrebbe di più (+0,33, contro +0,02 di 4.Cbd2). Dopo …cxd4 exd4 il cavallo nero arriva in b4 e cambia l’alfiere d3; la posizione finale è −0,36.'}},
]

ROOT = chess.STARTING_FEN


def _build():
    names, lines, families = openings.catalogue(), {}, {}
    for family in FAMILIES:
        board, root = chess.Board(), []
        for san in family['root'].split():
            root.append(board.push_san(san).uci())
        entries = []
        for slug, san, fallback in family['lines']:
            board, moves = chess.Board(), []
            for move in san.split():
                moves.append(board.push_san(move).uci())
            assert moves[:len(root)] == root, (family['id'], slug)
            named = names.get(board.epd(), ('', ''))[1]
            name = named.removeprefix(family['prefix']) if named and not fallback else fallback
            assert name, (family['id'], slug)
            line = {'id': f"{family['id']}:{slug}", 'family': family['id'], 'name': name, 'moves': moves, 'fen': board.fen(),
                    'idea': family.get('ideas', {}).get(slug)}
            lines[line['id']] = line
            entries.append(line)
        assert set(family.get('ideas', {})) <= {slug for slug, _, _ in family['lines']}, family['id']
        families[family['id']] = {**{k: family[k] for k in ('id', 'name', 'description')}, 'plan': family.get('plan', []),
                                  'rootMoves': root, 'lines': entries}
    return families, lines


FAMILY, LINE = _build()


def ideas(line_id):
    """The family's plan and the line's own idea, as shown next to a review or a drill of that line."""
    line = LINE.get(line_id)
    return {'plan': FAMILY[line['family']]['plan'], 'idea': line['idea']} if line else {'plan': [], 'idea': None}


def sans(moves, fen=ROOT):
    board, out = chess.Board(fen), []
    for uci in moves:
        move = chess.Move.from_uci(uci)
        out.append(board.san(move))
        board.push(move)
    return out


def tree(line_ids):
    """Book tree of the chosen lines, by position: EPD -> {uci: child EPD}, and the lines through each position."""
    children, through = {}, {}
    for ident in line_ids:
        board = chess.Board()
        through.setdefault(board.epd(), set()).add(ident)
        for uci in LINE[ident]['moves']:
            before = board.epd()
            board.push_uci(uci)
            children.setdefault(before, {})[uci] = board.epd()
            through.setdefault(board.epd(), set()).add(ident)
    return children, through


def terminal(family_id):
    """Lines of a family that no other line extends: the ends a review can reach."""
    lines = FAMILY[family_id]['lines']
    return [l['id'] for l in lines if not any(o is not l and o['moves'][:len(l['moves'])] == l['moves'] for o in lines)]


@lru_cache(1)
def _ends():
    """EPD -> lines and families whose final position it is."""
    ends = {}
    for ident, line in LINE.items():
        ends.setdefault(chess.Board(line['fen']).epd(), []).append(ident)
    for ident, family in FAMILY.items():
        board = chess.Board()
        for uci in family['rootMoves']:
            board.push_uci(uci)
        ends.setdefault(board.epd(), []).append('family:' + ident)
    return ends


@lru_cache(maxsize=2048)  # One entry per game: replaying them all at every reading took half a second.
def _reached(moves):
    board, seen = chess.Board(), set()
    for uci in json.loads(moves)[:40]:
        board.push_uci(uci)
        seen.update(_ends().get(board.epd(), ()))
    return frozenset(seen)


def met(con, color):
    """How many of the player's games with this colour reached the final position of each line."""
    counts = dict.fromkeys(list(LINE) + ['family:' + f for f in FAMILY], 0)
    for (moves,) in con.execute("""SELECT moves FROM games WHERE source NOT IN ('snapshot','drill','stockfish') AND initial_fen=?
                                   AND player_color=?""", (ROOT, color)):
        for ident in _reached(moves):
            counts[ident] += 1
    return counts


def init_schema(con):
    con.executescript('''
    CREATE TABLE IF NOT EXISTS opening_line_sessions(
      id TEXT PRIMARY KEY, family TEXT NOT NULL, color TEXT NOT NULL, lines TEXT NOT NULL, target TEXT,
      moves TEXT NOT NULL, errors TEXT NOT NULL, hints TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
      line_id TEXT, created_at TEXT NOT NULL, finished_at TEXT);
    CREATE TABLE IF NOT EXISTS opening_line_reviews(
      id TEXT PRIMARY KEY, line_id TEXT NOT NULL, color TEXT NOT NULL, streak INTEGER NOT NULL DEFAULT 0,
      due_at TEXT NOT NULL, last_at TEXT NOT NULL, reviews INTEGER NOT NULL DEFAULT 0, failures INTEGER NOT NULL DEFAULT 0);
    ''')


def reviews(con, color=None):
    rows = con.execute('SELECT * FROM opening_line_reviews' + (' WHERE color=?' if color else ''), (color,) if color else ())
    return {r['line_id'] if color else r['id']: dict(r) for r in rows}


def plan_rows(con):
    """Lines already reviewed come back in the daily plan when due; lines never reviewed are not prescribed."""
    rows = []
    for r in con.execute('SELECT * FROM opening_line_reviews WHERE reviews>0'):
        line = LINE.get(r['line_id'])
        if line:
            rows.append({'kind': 'line', 'id': r['id'], 'gameId': 'line:' + r['id'], 'ply': 0,
                         'title': FAMILY[line['family']]['name'] + (' col Bianco' if r['color'] == 'w' else ' col Nero'),
                         'theme': 'Ripassa la linea · ' + line['name'], 'stage': r['streak'], 'dueAt': r['due_at'],
                         'readyAt': r['due_at'], 'new': False})
    return rows


def weights(children, through, epd, due, counts, target):
    """Opponent choice among the book moves: towards the target line if possible, else weighted by the lines below each
    move, with more weight to lines met in the player's games and to lines due or failed."""
    options = children.get(epd, {})
    if target:
        towards = [uci for uci, child in options.items() if target in through[child]]
        if towards:
            return {towards[0]: 1.0}
    return {uci: sum(1 + 2 * counts.get(l, 0) + (3 if l in due else 0) for l in through[child]) for uci, child in options.items()}


class LineStart(BaseModel):
    family: str = Field(default='', max_length=40)
    color: str = Field(default='w', pattern='^[wb]$')
    lines: list[str] | None = Field(default=None, max_length=40)
    target: str | None = Field(default=None, max_length=80)


class LineMove(BaseModel):
    move: str = Field(pattern=r'^[a-h][1-8][a-h][1-8][qrbn]?$')
    version: int = Field(ge=0)


class LineVersion(BaseModel):
    version: int = Field(ge=0)


def install(app, database, now):
    def load(con, session_id):
        row = con.execute('SELECT * FROM opening_line_sessions WHERE id=?', (session_id,)).fetchone()
        if row is None:
            raise HTTPException(404, 'Sessione non trovata')
        return {**dict(row), 'moves': json.loads(row['moves']), 'errors': json.loads(row['errors']),
                'hints': json.loads(row['hints']), 'lines': json.loads(row['lines'])}

    def save(con, s):
        con.execute('''UPDATE opening_line_sessions SET moves=?,errors=?,hints=?,status=?,line_id=?,finished_at=? WHERE id=?''',
                    (json.dumps(s['moves']), json.dumps(s['errors']), json.dumps(s['hints']), s['status'], s['line_id'],
                     s['finished_at'], s['id']))

    def board_of(s):
        board = chess.Board()
        for uci in s['moves']:
            board.push_uci(uci)
        return board

    def mine(s, board):
        return board.turn == (s['color'] == 'w')

    def expected(s, board):
        children, _ = tree(s['lines'])
        return [board.san(chess.Move.from_uci(uci)) for uci in children.get(board.epd(), {})]

    def advance(con, s):
        """Opponent book moves until the player's turn; the session ends where the chosen lines end."""
        children, through = tree(s['lines'])
        board = board_of(s)
        due = {l for l, r in reviews(con, s['color']).items() if r['due_at'] <= now() or r['streak'] == 0}
        counts = met(con, s['color'])
        while children.get(board.epd()) and not mine(s, board):
            options = weights(children, through, board.epd(), due, counts, s['target'])
            uci = random.choices(list(options), weights=list(options.values()))[0]
            board.push_uci(uci)
            s['moves'].append(uci)
        if not children.get(board.epd()):
            finish(con, s, board, through)
        return board

    def finish(con, s, board, through):
        ends = sorted(through.get(board.epd(), ()), key=lambda l: (len(LINE[l]['moves']) != len(s['moves']), l))
        s['status'], s['finished_at'] = 'complete', now()
        s['line_id'] = ends[0] if ends else None
        if not s['line_id']:
            return
        success = not s['errors'] and not s['hints']
        key = f"{s['line_id']}:{s['color']}"
        row = con.execute('SELECT * FROM opening_line_reviews WHERE id=?', (key,)).fetchone()
        # Only a review that is due (or the first one) moves the schedule; earlier repetitions are practice.
        independent = row is None or row['due_at'] <= now()
        if independent:
            stage = min((row['streak'] if row else 0) + 1, len(training_schedule.INTERVAL_HOURS)) if success else 0
            hours = training_schedule.INTERVAL_HOURS[stage - 1] if success else 4
            due_at = (datetime.fromisoformat(now()) + timedelta(hours=hours)).isoformat()
            con.execute('''INSERT INTO opening_line_reviews(id,line_id,color,streak,due_at,last_at,reviews,failures) VALUES(?,?,?,?,?,?,1,?)
                ON CONFLICT(id) DO UPDATE SET streak=excluded.streak,due_at=excluded.due_at,last_at=excluded.last_at,
                reviews=reviews+1,failures=failures+excluded.failures''', (key, s['line_id'], s['color'], stage, due_at, now(), int(not success)))
        con.execute('INSERT OR IGNORE INTO training_reviews VALUES(?,?,?,?,?,?)', ('line', key, s['id'], now(), int(success), int(independent)))
        s['independent'] = independent

    def view(con, s, board, wrong=None, reply=None):
        line = LINE.get(s['line_id']) if s['line_id'] else None
        review = con.execute('SELECT * FROM opening_line_reviews WHERE id=?', (f"{s['line_id']}:{s['color']}",)).fetchone() if line else None
        ply = len(s['moves'])
        shown = s['status'] == 'active' and (str(ply) in s['hints'] or str(ply) in s['errors'])
        return {'id': s['id'], 'family': s['family'], 'familyName': FAMILY[s['family']]['name'], 'color': s['color'],
                'status': s['status'], 'version': ply, 'fen': board.fen(), 'moves': s['moves'], 'sans': sans(s['moves']),
                'turn': 'w' if board.turn else 'b', 'legalMoves': [m.uci() for m in board.legal_moves] if s['status'] == 'active' else [],
                'errors': [{'ply': int(p), 'played': v['played'], 'expected': v['expected']} for p, v in sorted(s['errors'].items(), key=lambda x: int(x[0]))],
                'hints': len(s['hints']), 'expected': expected(s, board) if shown else None, 'wrong': wrong, 'reply': reply,
                'target': LINE[s['target']]['name'] if s['target'] in LINE else None,
                'line': {'id': line['id'], 'name': line['name']} if line else None,
                'plan': FAMILY[s['family']]['plan'], 'idea': (LINE.get(s['target']) or line or {}).get('idea'),
                'review': {'streak': review['streak'], 'dueAt': review['due_at']} if review else None,
                'independent': s.get('independent')}

    @app.get('/api/opening-lines')
    def catalog(color: str = 'w'):
        if color not in ('w', 'b'):
            raise HTTPException(422, 'Colore non valido')
        with database() as con:
            counts, done = met(con, color), reviews(con, color)
        out = []
        for family in FAMILY.values():
            ends = set(terminal(family['id']))
            board = chess.Board()
            for uci in family['rootMoves']:
                board.push_uci(uci)
            lines = [{'id': l['id'], 'name': l['name'], 'sans': sans(l['moves']), 'fen': l['fen'], 'met': counts[l['id']], 'idea': l['idea'],
                      'terminal': l['id'] in ends,
                      'review': {k: done[l['id']][k] for k in ('streak', 'reviews', 'failures')} | {'dueAt': done[l['id']]['due_at'], 'due': done[l['id']]['due_at'] <= now()} if l['id'] in done else None}
                     for l in family['lines']]
            out.append({'id': family['id'], 'name': family['name'], 'description': family['description'], 'plan': family['plan'], 'fen': board.fen(),
                        'games': counts['family:' + family['id']], 'lines': lines})
        return out

    @app.post('/api/opening-lines/sessions')
    def start(body: LineStart):
        target = body.target if body.target in LINE else None
        family = LINE[target]['family'] if target else body.family
        if family not in FAMILY:
            raise HTTPException(404, 'Apertura non trovata')
        ends = terminal(family)
        chosen = [l for l in (body.lines or ends) if l in ends] or ends
        if target:
            # A line opened from the plan is always included, with the lines it passes through.
            chosen = sorted(set(chosen) | {l for l in ends if LINE[l]['moves'][:len(LINE[target]['moves'])] == LINE[target]['moves']})
        s = {'id': str(uuid.uuid4()), 'family': family, 'color': body.color, 'lines': chosen, 'target': target, 'moves': [],
             'errors': {}, 'hints': {}, 'status': 'active', 'line_id': None, 'finished_at': None}
        with database() as con:
            con.execute('BEGIN IMMEDIATE')
            con.execute('''INSERT INTO opening_line_sessions(id,family,color,lines,target,moves,errors,hints,created_at)
                           VALUES(?,?,?,?,?,?,?,?,?)''', (s['id'], family, body.color, json.dumps(chosen), target, '[]', '{}', '{}', now()))
            board = advance(con, s)
            save(con, s)
            return view(con, s, board)

    @app.get('/api/opening-lines/sessions/{session_id}')
    def read(session_id: str):
        with database() as con:
            s = load(con, session_id)
            return view(con, s, board_of(s))

    def active(con, session_id, version):
        s = load(con, session_id)
        if s['status'] != 'active' or version != len(s['moves']):
            raise HTTPException(409, 'La sessione è cambiata: riaprila per continuare.')
        return s

    @app.post('/api/opening-lines/sessions/{session_id}/move')
    def move(session_id: str, body: LineMove):
        with database() as con:
            con.execute('BEGIN IMMEDIATE')
            s = active(con, session_id, body.version)
            board = board_of(s)
            chosen = chess.Move.from_uci(body.move)
            if chosen not in board.legal_moves:
                raise HTTPException(422, 'Mossa non legale')
            children, _ = tree(s['lines'])
            book = children.get(board.epd(), {})
            board.push(chosen)
            after = board.epd()
            board.pop()
            if after not in book.values():
                # Out of book: the move is not played; the error counts once per position, with every move tried.
                played, entry = board.san(chosen), s['errors'].setdefault(str(len(s['moves'])), {'played': [], 'expected': expected(s, board)})
                if played not in entry['played']:
                    entry['played'].append(played)
                save(con, s)
                return view(con, s, board, wrong={'san': played, 'expected': entry['expected']})
            s['moves'].append(next(uci for uci, epd in book.items() if epd == after))
            mark = len(s['moves'])
            board = advance(con, s)
            save(con, s)
            reply = s['moves'][mark] if len(s['moves']) > mark else None
            return view(con, s, board, reply=reply)

    @app.post('/api/opening-lines/sessions/{session_id}/hint')
    def hint(session_id: str, body: LineVersion):
        with database() as con:
            con.execute('BEGIN IMMEDIATE')
            s = active(con, session_id, body.version)
            s['hints'][str(len(s['moves']))] = True
            save(con, s)
            return view(con, s, board_of(s))
