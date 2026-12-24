import chess
from backend import explain, insights
from test_insights import value


def why(fen, best, actual, best_cp=0, actual_cp=-400, best_mate=None, actual_mate=None):
    b = chess.Board(fen)
    return explain.explain(fen, actual[0], value(b, best, best_cp, best_mate), value(b, actual, actual_cp, actual_mate))


def test_a_free_pawn_that_leaves_the_queen_en_prise():
    result = why('rnbqkb1r/pp2pppp/2p2n2/3p4/2PP4/1Q6/PP2PPPP/RNB1KBNR w KQkq - 0 4', ['g1f3', 'd5c4'], ['b3b7', 'c8b7', 'g1f3'])
    assert result['motif'] == 'hanging' and result['focus'] == ['b7']
    assert result['text'] == 'Qxb7 prende un pedone, ma la donna in b7 non è difesa: 4… Bxb7 la cattura.'
    assert result['line'] == ['b3b7', 'c8b7', 'g1f3'] and result['better'].startswith('Stockfish preferisce Nf3')


def test_moving_the_only_defender_and_ignoring_an_existing_attack():
    moved = why('4r1k1/5ppp/8/4B3/8/5N2/5PPP/6K1 w - - 0 1', ['e5c3', 'e8e2'], ['f3g5', 'e8e5', 'g5f3'])
    assert moved['motif'] == 'undefended'
    assert moved['text'] == 'Ng5 sposta il cavallo da f3 e lascia senza difesa l’alfiere in e5: 1… Rxe5 lo cattura.'
    ignored = why('4r1k1/5ppp/8/4B3/8/8/5PPP/6K1 w - - 0 1', ['e5c3', 'e8e2'], ['h2h3', 'e8e5'])
    assert ignored['motif'] == 'ignored_threat'
    assert ignored['text'] == 'L’alfiere in e5 era già attaccato e h3 non lo protegge: 1… Rxe5 lo cattura.'


def test_knight_fork_and_the_winning_alternative():
    result = why('r3k3/8/8/8/3n4/8/7P/R3K3 w Q - 0 1', ['a1a8'], ['h2h3', 'd4c2', 'e1d2', 'c2a1'], best_cp=900)
    assert result['motif'] == 'fork' and result['focus'] == ['c2', 'e1', 'a1']
    assert 'attacca insieme il re in e1 e la torre in a1 (forchetta)' in result['text']
    assert result['better'] == 'Con Rxa8+ vincevi una torre: 1. Rxa8+.'


def test_a_slow_trap_for_a_greedy_bishop():
    result = why('2k5/pp6/8/8/3B4/8/5PPP/6K1 w - - 0 1', ['h2h4', 'b7b6'], ['d4a7', 'b7b6', 'h2h3', 'c8b7', 'g2g4', 'b7a7'])
    assert result['motif'] == 'trapped'
    assert result['text'] == 'Bxa7 prende un pedone, ma l’alfiere in a7 resta intrappolato: dopo 1… b6 e 2… Kb7 non ha più case sicure.'


def test_mates_for_and_against_the_player():
    back_rank = why('4r1k1/5ppp/8/8/8/8/5PPP/3R2K1 b - - 0 1', ['h7h6', 'd1d7'], ['e8e7', 'd1d8', 'e7e8', 'd8e8'], actual_mate=-2)
    assert back_rank['motif'] == 'mate' and back_rank['text'].startswith('Dopo Re7 il Bianco ha un matto in 2: 2. Rd8+ Re8 3. Rxe8#.')
    assert back_rank['text'].endswith('Il tuo re è chiuso sulla traversa dai suoi stessi pezzi.')
    missed = why('6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1', ['d1d8'], ['d1d7', 'g8f8'], best_cp=100000, actual_cp=0, best_mate=1)
    assert missed['motif'] == 'missed_mate' and missed['text'] == 'Avevi un matto in 1: 1. Rd8#. Rd7 lo lascia sfuggire.'
    assert missed['better'] is None


def test_no_material_loss_is_described_as_positional_or_said_to_have_no_simple_rule():
    b = chess.Board(); b.push_san('e4'); b.push_san('e5')
    result = why(b.fen(), ['g1f3', 'b8c6'], ['e1e2', 'g8f6'], best_cp=50, actual_cp=-100)
    assert result['motif'] == 'positional' and 'pedoni davanti al tuo re' in result['text']
    quiet = why('7k/8/8/8/8/8/8/K7 w - - 0 1', ['a1a2', 'h8g7'], ['a1b1', 'h8g8', 'b1c2'], best_cp=50, actual_cp=-300)
    assert quiet['motif'] == 'engine' and quiet['title'] == 'Nessuna regola semplice'
    assert quiet['text'] == 'Qui non c’è una regola semplice da imparare: la differenza con Ka2 si vede solo calcolando a lungo. Se non la vedi, passa oltre.'
    assert quiet['better'] == 'Stockfish preferisce Ka2.' and quiet['line'] == ['a1b1', 'h8g8', 'b1c2']


def test_a_move_that_loses_nothing_but_misses_a_won_piece_is_a_missed_gain():
    # Game 102, 5. Nf3?: 5. d3 wins the e4 knight (it cannot move because of Ng6+), the move played only keeps equality.
    fen = 'rnb1kb1r/pppp1ppp/8/4N3/4n2q/8/PPPPQPPP/RNB1KB1R w KQkq - 2 5'
    result = why(fen, ['d2d3', 'h4f2', 'e2f2', 'e4f2', 'e1f2', 'f8c5', 'c1e3', 'c5e3', 'f2e3', 'd7d5'],
                 ['e5f3', 'h4e7', 'b1c3', 'e4c3', 'd2c3', 'e7e2', 'f1e2', 'b8c6'], best_cp=634, actual_cp=30)
    assert result['motif'] == 'missed_gain' and result['title'] == 'Occasione mancata'
    assert result['text'] == 'Nf3 non perde materiale, ma lascia sfuggire un’occasione: c’era una mossa che vinceva un cavallo.'
    assert result['better'].startswith('Con d3 vincevi un cavallo, in cambio di un pedone: 5. d3 Qxf2+') and result['bestWins']


def test_small_losses_and_best_moves_have_no_explanation():
    b = chess.Board()
    assert why(b.fen(), ['e2e4'], ['e2e3'], best_cp=30, actual_cp=0) is None
    assert why(b.fen(), ['e2e4'], ['e2e4'], best_cp=30, actual_cp=30) is None


def test_insights_carry_the_explanation():
    b = chess.Board('4r1k1/5ppp/8/4B3/8/8/5PPP/6K1 w - - 0 1')
    result = insights.public(insights.compare(b.fen(), 'h2h3', value(b, ['e5c3', 'e8e2'], 0), value(b, ['h2h3', 'e8e5'], -400)))
    assert insights.VERSION == 15 and result['explanation']['motif'] == 'ignored_threat'


def test_a_line_cut_in_the_middle_of_an_exchange_does_not_hide_a_lost_piece():
    # Real game: Ba4 drops the knight, while Stockfish's Rad1 line stops before White recaptures on d5.
    fen = 'r3r1k1/5pp1/p1bb1q1p/2p5/8/1BN5/PPP2PPP/R3RQK1 w - - 0 18'
    result = why(fen, ['a1d1', 'e8e1', 'f1e1', 'a8e8', 'e1d2', 'd6e5', 'c3d5', 'c6d5'],
                 ['b3a4', 'c6a4', 'c3a4', 'f6f4', 'g2g3', 'f4a4', 'b2b3', 'a4c6'], best_cp=21, actual_cp=-570)
    assert result['motif'] == 'material'
    assert result['text'].startswith('Dopo Ba4 la risposta più forte del Nero (18… Bxa4 19. Nxa4 Qf4')
    assert result['text'].endswith('ti costa un cavallo.')


def test_a_loss_found_only_in_the_pending_recapture_still_names_the_piece():
    # The line ends with the queen landing on h5, where the knight takes it: nothing is captured inside the line.
    result = why('6k1/8/5n2/8/8/8/7P/3Q2K1 w - - 0 1', ['d1d2', 'g8h8'], ['h2h3', 'g8h8', 'd1h5'], best_cp=900, actual_cp=0)
    assert result is not None and 'donna' in result['text']


def test_the_better_line_shows_every_capture_it_counts():
    # The queen falls on the seventh half-move: a text cut at six named a gain the line never showed.
    result = why(chess.STARTING_FEN, ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1c4', 'd8g5', 'f3g5'], ['a2a3', 'e7e5'], best_cp=900, actual_cp=0)
    assert result['bestWins']
    assert result['better'] == 'Con e4 vincevi una donna: 1. e4 e5 2. Nf3 Nc6 3. Bc4 Qg5 4. Nxg5.'


def test_traded_pieces_cancel_and_the_pending_recapture_is_shown():
    # 4. d5 in a real game: the queens come off on d1, so dxe5 wins three pawns, not a queen and three pawns.
    fen = 'rn1qkbnr/ppp2ppp/3pb3/4p3/3PP3/5N2/PPP2PPP/RNBQKB1R w KQkq - 1 4'
    result = why(fen, ['d4e5', 'a7a6', 'c1f4', 'g8e7', 'e5d6', 'e7g6', 'd6c7', 'd8d1'], ['d4d5', 'e6d7'], best_cp=175, actual_cp=65)
    assert result['better'] == 'Con dxe5 vincevi tre pedoni: 4. dxe5 a6 5. Bf4 Ne7 6. exd6 Ng6 7. dxc7 Qxd1+ 8. Kxd1.'
    assert result['bestLine'][-1] == 'e1d1' and result['bestWins']


def test_a_line_cut_before_a_forced_recapture_is_continued_until_the_exchange_ends():
    from backend.engine import evaluator
    board = chess.Board('r1bqkbnr/1ppp1ppp/p1n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 4')
    settled = evaluator.settle(board, {'pv': ['b5c6'], 'san': ['Bxc6'], 'cp': 0, 'mate': None})
    assert settled['pv'][1] in ('d7c6', 'b7c6') and len(settled['pv']) == 3 and len(settled['san']) == 3
    # A line that ends on a quiet move stays as it is.
    quiet = {'pv': ['g1f3'], 'san': ['Nf3'], 'cp': 20, 'mate': None}
    assert evaluator.settle(chess.Board(), quiet) is quiet


def test_the_better_move_is_the_point_only_when_no_other_move_comes_close():
    fen = 'r3k3/8/8/8/3n4/8/7P/R3K3 w Q - 0 1'
    b = chess.Board(fen)
    best, actual = value(b, ['a1a8'], 900), value(b, ['h2h3', 'd4c2', 'e1d2', 'c2a1'], -400)
    # A rook move that wins almost as much: Rxa8+ is no longer presented as the one winning blow.
    close, far = value(b, ['a1a7'], 880), value(b, ['a1a7'], 300)
    shared = explain.explain(fen, 'h2h3', best, actual, [best, close])
    assert shared['motif'] == 'fork' and not shared['bestWins']
    assert shared['better'] == 'Stockfish preferisce Rxa8+: 1. Rxa8+. Quasi altrettanto buona era Ra7: non c’era un solo colpo da trovare.'
    assert explain.explain(fen, 'h2h3', best, actual, [best, far])['better'] == 'Con Rxa8+ vincevi una torre: 1. Rxa8+.'
    # The move played is never its own rival.
    assert explain.explain(fen, 'h2h3', best, actual, [best, actual])['better'] == 'Con Rxa8+ vincevi una torre: 1. Rxa8+.'


def test_a_recapture_that_opens_the_file_to_the_rook_is_not_a_trapped_knight():
    # Game 106: 7. b4? Bxb4 pins the knight, but the loss is the rook: 8. axb4 opens the a-file for Qxa1.
    fen = 'r1b1kb1r/ppp2ppp/2n1pn2/q7/3P4/P1N2N2/1PP2PPP/R1BQKB1R w KQkq - 1 7'
    result = why(fen, ['c1d2', 'a7a6', 'f1d3', 'a5b6'], ['b2b4', 'f8b4', 'a3b4', 'a5a1', 'c3b5', 'e8g8', 'b5c7', 'a8b8'],
                 best_cp=164, actual_cp=-356)
    assert result['motif'] == 'opened_line' and result['focus'] == ['a3', 'a1']
    assert result['text'] == ('Dopo b4, 7… Bxb4 prende un pedone: se lo riprendi con 8. axb4 liberi la linea a5–a1 '
                              'e 8… Qxa1 cattura la torre.')


def test_a_pin_that_wins_nothing_yet_is_named_with_what_saving_the_piece_costs():
    # Game 142, 10. Nc3?: 10... Bb4 pins the knight to the king, Ne4 attacks it too; a3 Bxc3+ bxc3 saves the material
    # but leaves doubled c-pawns and an isolated a-pawn, which 10. Nbd2 does not.
    fen = 'r2qk2r/ppp3pp/2nb1p2/5b2/4n2B/5N2/PPP1QPPP/RN2KB1R w KQkq - 2 10'
    result = why(fen, ['b1d2', 'd8e7', 'd2e4', 'f5e4', 'e1c1', 'e8c8', 'f3d2', 'e4f5', 'e2e7', 'd6e7'],
                 ['b1c3', 'd6b4', 'a2a3', 'b4c3', 'b2c3', 'd8d5', 'e2b5', 'e8c8', 'b5d5', 'd8d5'], best_cp=-58, actual_cp=-303)
    assert result['motif'] == 'pressure' and result['title'] == 'Pezzo inchiodato' and result['focus'] == ['c3', 'b4']
    assert result['text'].startswith('Dopo Nc3, 10… Bb4 inchioda il cavallo in c3 al re: è attaccato da due pezzi e difeso da uno solo.')
    assert result['text'].endswith('11. a3 Bxc3+ 12. bxc3 Qd5 13. Qb5 O-O-O 14. Qxd5 Rxd5 e ti restano pedoni doppiati in colonna c e un pedone isolato in a3.')


def test_a_check_that_uncovers_an_attack_on_the_queen_is_a_discovered_attack_not_a_fork():
    # Game 16, 15. Qxd3?: 15... Bxf2+ also hits king and rook, but the point is the queen in d8 now seeing the queen in d3.
    fen = 'r2q1rk1/1p2npp1/p1b1p2p/4P3/1PPb4/N2p1N1P/P4PP1/1RBQR1K1 w - - 1 15'
    result = why(fen, ['b1b3', 'c6f3', 'd1f3', 'e7c6', 'b3d3', 'c6b4', 'd3b3', 'd4c5'],
                 ['d1d3', 'd4f2', 'g1f2', 'd8d3', 'b1b2', 'c6f3', 'b2d2', 'd3h7'], best_cp=-10, actual_cp=-864)
    assert result['motif'] == 'discovered' and result['focus'] == ['d8', 'd3']
    assert result['text'] == ('Qxd3 prende un pedone, ma 15… Bxf2+ dà scacco, sposta l’alfiere e scopre la donna in d8, che attacca '
                              'la donna in d3 (attacco di scoperta): devi rispondere allo scacco e non puoi salvarla.')


def test_an_even_trade_names_the_piece_left_attacked_not_a_fork_of_the_traded_queen():
    # Game 125, 11. Qe3?: the queens go off, then the pawn takes the bishop in b5 and the pinned knight cannot take back.
    fen = 'r1b1k1nr/pp4pp/2p5/1B1pq3/1b6/2N2Q2/PPP2PPP/R1B1K2R w KQkq - 2 11'
    result = why(fen, ['f3e2', 'e5e2', 'b5e2', 'c8f5'], ['f3e3', 'e5e3', 'c1e3', 'b4c3', 'b2c3', 'c6b5', 'e1c1', 'g8f6'], best_cp=-42, actual_cp=-606)
    assert result['motif'] == 'after_trade' and result['focus'] == ['b5', 'c6']
    assert result['text'] == ('Dopo Qe3 il cambio 11… Qxe3+ 12. Bxe3 è alla pari, ma l’alfiere in b5 resta attaccato dal pedone in c6: cxb5 lo cattura; '
                              'il cavallo in c3 non può riprendere, perché è inchiodato dall’alfiere in b4.')
    assert result['better'].endswith('Così a riprendere è proprio l’alfiere in b5, che si toglie dalla presa.')


def test_after_an_even_trade_the_piece_can_be_undefended_or_taken_by_a_cheaper_one():
    # Rooks traded, then a pawn takes the knight: defended (the king) or not.
    line = ['g2g3', 'e8e1', 'g1g2', 'd5c4']
    assert why('4r1k1/8/8/3p4/2N5/1P6/6P1/4R1K1 w - - 0 1', ['c4e3', 'd5d4'], line)['motif'] != 'after_trade'  # Not taken back: no trade.
    fen = '4r1k1/8/8/3p4/2N5/{}/3K2P1/4R3 w - - 0 1'
    line = ['g2g3', 'e8e1', 'd2e1', 'd5c4']
    free = why(fen.format('8'), ['c4e3', 'd5d4'], line)
    assert free['motif'] == 'after_trade' and free['text'].endswith('dxc4 lo cattura e nessuno lo difende.')
    assert free['better'].endswith('Così il cavallo lascia subito c4.')
    cheap = why(fen.format('1P6'), ['c4e3', 'd5d4'], line + ['b3c4'])
    assert cheap['text'].endswith('dxc4 lo cattura e, anche se riprendi, il pedone vale meno.')


def test_a_queen_taken_back_after_taking_a_queen_is_a_trade_and_the_missed_fork_is_named():
    # Game 291, 12. Qxe7+: it read «the queen in e7 is not defended».
    fen = '1n2k1nr/1rp1q1bp/p2pQ1p1/8/4P3/8/PPP2PPP/RNB1K2R w KQk - 1 12'
    result = why(fen, ['e6c8', 'e8f7', 'c8b7', 'b8d7'], ['e6e7', 'g8e7', 'c2c3', 'a6a5'], best_cp=690, actual_cp=-508)
    assert result['motif'] == 'missed_gain'
    assert result['text'] == 'Qxe7+ è un cambio e non perde materiale, ma lascia sfuggire un’occasione: c’era una mossa che vinceva una torre.'
    assert result['better'].endswith('Qc8+ dà scacco e attacca anche la torre in b7: parato lo scacco, la prendi.')


def test_a_trade_that_only_worsens_the_position_is_not_a_hanging_piece():
    result = why('6k1/5ppp/8/2p5/3b4/4B3/5PPP/6K1 w - - 0 1', ['e3d2', 'g8f8'], ['e3d4', 'c5d4'], best_cp=0, actual_cp=-300)
    assert result['motif'] == 'engine' and result['text'].startswith('Bxd4 è un cambio e non perde materiale. Qui non c’è una regola semplice')


def test_a_sound_capture_or_defended_piece_counts_what_is_given_and_taken():
    # Game 165, 11. Nxe7: the knight had just taken a bishop.
    fen = 'r1b1k3/pppqb1p1/3p1pNn/4p3/2BnP2p/3P3P/PPP2PP1/RNBQ1RK1 w q - 3 11'
    assert explain.sound(fen, 'g6e7', 'd7e7') == (
        'Nxe7 ha già preso un alfiere, quindi 11… Qxe7 non cattura il cavallo gratis: è un cambio alla pari e dopo non perdi altro. '
        'Sei in vantaggio di materiale: i cambi alla pari ti aiutano.')
    assert explain.sound(fen, 'g6e7', 'a7a6') is None
    # A defended knight: taken by a rook it wins material, by a bishop it is a trade.
    rook = '4r1k1/8/8/8/8/3P4/8/2N3K1 w - - 0 1'
    assert explain.sound(rook.replace('2N3K1', '6K1').replace('3P4', '2NP4'), 'c3e4', 'e8e4') == (
        'Se 1… Rxe4 cattura il cavallo, riprendi una torre con 2. dxe4: prendi più di quanto perdi.')
    assert explain.sound('6k1/8/8/5b2/8/2NP4/8/6K1 w - - 0 1', 'c3e4', 'f5e4').endswith('è un cambio alla pari e dopo non perdi altro.')


def test_a_quiet_mistake_names_what_the_better_move_did_at_once():
    # Game 289, 4. Nf3: the check that costs castling. Game 279, 8. c3: a free pawn. Game 271, 21. Ra4: an attack.
    check = why('rnbqkbnr/pp1p2pp/2p2p2/4N3/4P3/8/PPPP1PPP/RNBQKB1R w KQkq - 0 4', ['d1h5', 'e8e7', 'h5f7'], ['e5f3', 'd7d5'], best_cp=324, actual_cp=0)
    assert check['motif'] == 'missed_idea' and check['title'] == 'Idea non vista'
    assert check['text'] == ('Con Qh5+ davi scacco e il re avversario doveva muoversi in e7: il Nero non poteva più arroccare e il suo re restava esposto.')
    pawn = why('rn1qkbnr/pb3ppp/1p6/3pp3/8/1B3N2/PPPP1PPP/RNBQ1RK1 w kq - 0 8', ['f3e5', 'f8d6'], ['c2c3', 'e5e4'], best_cp=258, actual_cp=0)
    assert pawn['motif'] == 'missed_idea' and pawn['text'] == 'Con Nxe5 prendevi il pedone in e5: nessuno lo difendeva.'
    attack = why('r4rk1/5ppp/p7/5b2/1n6/1PN2N1P/1PP1RKP1/R7 w - - 6 21', ['f3d4', 'f5g6'], ['a1a4', 'a8b8', 'e2d2'], best_cp=197, actual_cp=0)
    assert attack['text'] == 'Con Nd4 attaccavi subito l’alfiere in f5: il Nero doveva occuparsene.' and attack['focus'] == ['d4', 'f5']


def test_a_threat_the_move_allows_is_named_only_when_the_better_move_prevented_it():
    # Game 277, 5. Nxf7, and game 276, 27. Ra8+.
    mate = why('r1bqkb1r/pppp1ppp/2n5/4p1N1/2B1n3/8/PPPP1PPP/RNBQK2R w KQkq - 0 5', ['c4f7', 'e8e7', 'd2d4'], ['g5f7', 'd8h4'], best_cp=0, actual_cp=-140)
    assert mate['motif'] == 'reply' and mate['title'] == 'Attacco permesso'
    assert mate['text'] == 'Dopo Nxf7 il Nero gioca 5… Qh4 e minaccia matto in una mossa (Qxf2#): devi pararlo subito. Con Bxf7+ questa minaccia non c’era.'
    fen = '2k2r2/R4bpp/1p1b4/2pP1p2/2P4B/5P2/4r1PP/5RK1 w - - 6 27'
    rook = why(fen, ['f1b1', 'd6b8'], ['a7a8', 'c8b7', 'a8f8', 'd6f8'], best_cp=415, actual_cp=0)
    assert rook['motif'] == 'reply' and '27… Kb7 e attacca la torre in a8' in rook['text'] and rook['focus'] == ['b7', 'a8']
    # The same answer against the better move: it is not what made the difference.
    same = why(fen, ['a7a8', 'c8b7'], ['a7a8', 'c8b7'])
    assert same is None
    knight = why('4k3/pp6/8/8/8/8/5PPP/1N4K1 w - - 0 1', ['b1c3', 'a7a6'], ['b1a3', 'b7b5', 'a3b5'], best_cp=0, actual_cp=-100)
    assert knight['motif'] != 'reply'


def test_a_single_pawn_lost_at_once_is_a_reason():
    # Game 288, 39. b5.
    result = why('6k1/1R3p1p/4b3/8/1P6/B6P/3r1PPK/8 w - - 1 39', ['f2f3', 'd2a2'], ['b4b5', 'd2f2'], best_cp=256, actual_cp=0)
    assert result['motif'] == 'ignored_threat' and result['text'].startswith('Il pedone in f2 era già attaccato e b5 non lo protegge')


def test_a_passive_piece_is_named_with_its_squares_and_a_big_loss_is_not_blamed_on_it():
    # Game 257, 21. Rad1.
    fen, best, played = 'r2q1rk1/5p1p/2bp2p1/8/1p5n/1P4N1/P2QBPPP/R3R1K1 w - - 2 21', ['e2f1', 'd8f6'], ['a1d1', 'd6d5']
    big = why(fen, best, played, best_cp=298, actual_cp=0)
    assert big['motif'] == 'positional' and 'lascia la torre in e1 con una casa sola a disposizione, mentre dopo Bf1 ne avrebbe 10' in big['text']
    assert big['text'].endswith('Da sola non spiega tutta la perdita: il resto si vede solo calcolando a lungo.')
    assert 'Da sola' not in why(fen, best, played, best_cp=120, actual_cp=0)['text']


def test_the_same_material_on_both_lines_is_no_gain_and_a_queen_trade_against_a_bare_king_is_the_reason():
    # Game 301, 20. Qxd5: both captures take the knight back, but only one keeps the queens on.
    fen = '2kr2r1/p2qb3/p6p/2pnB1p1/P1P5/8/5PPP/R2Q1RK1 w - - 0 20'
    best = ['c4d5', 'd7d5', 'd1g4', 'd5d7', 'g4c4', 'g8g6', 'f1e1', 'g6b6']
    played = ['d1d5', 'd7d5', 'c4d5', 'd8d5', 'f2f4', 'c8d7', 'g2g3', 'c5c4']
    result = why(fen, best, played, best_cp=220, actual_cp=-50)
    assert result['motif'] == 'queens' and result['title'] == 'Cambio delle donne' and result['focus'] == ['c8']
    assert result['text'] == ('Qxd5 porta al cambio delle donne (20… Qxd5 21. cxd5), ma il re avversario in c8 non ha pedoni davanti e il tuo sì: '
                              'conveniva tenerle per attaccarlo. Con cxd5 la tua donna restava in gioco e poteva dare scacco con 21. Qg4+.')
    assert 'vincevi' not in result['better'] and result['better'].endswith('Il materiale guadagnato è lo stesso con le due mosse.')
    assert result['bestWins'] is False
    # With pawns in front of the king the trade is not blamed.
    covered = why(fen.replace('p2qb3', 'pppqb3').replace('p6p', '7p'), best, played, best_cp=220, actual_cp=-50)
    assert covered is None or covered['motif'] != 'queens'
