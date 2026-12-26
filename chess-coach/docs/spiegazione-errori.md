# Perché è un errore

Data: 19 ottobre 2026. Descrive la frase che spiega un errore in parole semplici, come viene costruita e quali sono i limiti.

## Perché

Stockfish dice *quanto* una mossa peggiora la posizione, non *perché*. Quando la causa è un pezzo in presa lo si vede subito; quando è una forchetta due mosse dopo, una donna che resta senza case o un matto sulla traversa, la valutazione e le frecce non bastano. La spiegazione legge la confutazione trovata da Stockfish e la racconta in una frase.

## Dove compare

- **Rivedi**, nel riepilogo della partita, sotto le scelte di Stockfish, quando selezioni la mossa nell'elenco o sul grafico;
- **Rivedi → Mosse → Revisione passo passo**, in cima alla mossa selezionata;
- il commento dopo un Puzzle o una posizione di Blunder prevention sbagliati, lo storico dei tentativi e le mosse più costose della partita.
- **Valutazione del drill** (anche per «Converti il vantaggio»), dal 26 dicembre 2026: sotto la decisione critica selezionata nell'elenco. Riguarda le mosse del drill, non quelle della partita di partenza;
- **Gioca**, durante la partita, dietro il tasto rosso **⚠ Perché è un blunder** dopo una tua mossa che perde almeno 3,00 (vedi sotto).

Compare per ogni mossa che perde almeno 0,80 rispetto alla migliore, oppure quando concede o manca un matto. Se nessuno dei motivi qui sotto è verificato, la spiegazione non inventa una causa: dice **Nessuna regola semplice** e consiglia di passare oltre (dal 23 dicembre 2026; prima riportava la sola linea di Stockfish, che non insegna niente), e offre il tasto **Mostra**, che apre una finestra dove la variante si gioca da sola, partendo dalla linea migliore quando è quella a vincere materiale (campo `bestWins`) (una mossa ogni 1,2 secondi, ▶/⏸ per riprodurla o fermarla, ← → per scorrerla a mano). Vedere come la posizione peggiora mossa dopo mossa spiega la valutazione meglio di una frase generica. Negli altri casi **Guarda la variante sulla scacchiera** apre una scacchiera piccola: **Dopo la tua mossa** riproduce la confutazione, **Mossa migliore** la linea di Stockfish, con le frecce ← → per scorrere. All'apertura la colonna scorre da sola fino a mostrarla: prima, nel riepilogo di Rivedi, si apriva sotto il bordo e il tasto sembrava non fare nulla.

Quella scacchiera è anche una **scacchiera di analisi**, sul modello di «Analizza con Lichess»:

- **barra di valutazione** verticale accanto alla scacchiera, per ogni posizione mostrata;
- **mosse di Stockfish**: la migliore come freccia blu (si spegne con «Freccia della mossa migliore»), le prime tre in elenco sotto la scacchiera, con il punteggio sulla scala oggettiva; un clic la gioca;
- **mosse tue**: muovendo un pezzo si esce dalla variante («Fuori dalla variante · …»); ← → scorrono anche le mosse fuori linea, una nuova mossa a metà le sostituisce da lì in avanti, **↩ Torna alla variante** riporta al punto di uscita. Giocare la mossa successiva della variante fa solo un passo avanti lungo la linea;
- **giudizio**: ogni mossa fuori linea è giudicata con la regola unica della revisione (`review_loss`, `missed_mate`, `review_label`; [giudizio-mosse.md](giudizio-mosse.md)): «prima scelta di Stockfish», buona scelta, imprecisione, errore o matto mancato, con quanto perde e la valutazione dopo la mossa.

Le analisi vengono da `POST /api/analysis/position` (`backend/position_analysis.py`): con `{fen}` restituisce valutazione dal punto di vista di chi muove, posizione finale (`terminal`: matto o patta) e le tre migliori mosse (MultiPV 3, 15.000 nodi per linea); con `{fen, move}` aggiunge il giudizio di quella mossa. I risultati restano in cache (512 posizioni sul server, tutta la sessione nel browser). La finestra di **Mostra** (linea di Stockfish, indizi dei Puzzle) resta solo riproduzione: lì la freccia della mossa migliore rivelerebbe la soluzione.

## Perché è un blunder (in Gioca)

Dal 30 novembre 2026, durante una partita contro Maia (o Stockfish nelle confutazioni), dopo ogni tua mossa il browser chiede `GET /api/games/{id}/blunder?ply=N`, dove N è la tua ultima mossa (`web/src/BlunderAlert.tsx`, `backend/live_eval.py`).

- **Nessuna ricerca in più.** La barra di valutazione chiede già una valutazione rapida (30.000 nodi) di ogni posizione della partita. Ora quella valutazione resta in cache sul server, per posizione (`live_eval.quick`, 1.024 posizioni), e il controllo confronta le due della barra: prima della mossa (la linea di Stockfish è la «mossa migliore») e dopo (girata dalla parte di chi ha mosso, con la mossa in testa: è la «sequenza cattiva»).
- **Regola.** `review_loss` con la franchigia di ±6 ([giudizio-mosse.md](giudizio-mosse.md)); è un blunder da 3,00 in su (`BLUNDER_CP`), la soglia del ?? di Rivedi. Una mossa uguale alla prima scelta di Stockfish, una mossa obbligata o uno scacco matto non lo sono mai.
- **Solo per un blunder** le due linee si completano con `Evaluator.settle` (niente scambi tagliati a metà) e passano a `explain.explain`; se la spiegazione manca del tutto (`explain` restituisce `None`), la frase riporta la linea di Stockfish (`live_eval.fallback`, motivo `engine`).
- **Aiuto solo se annulli.** Guardare la spiegazione è libero: la partita, le statistiche e la mossa successiva non cambiano. Aprendo la finestra il browser chiama `POST /api/games/{id}/blunder/seen` (`{ply, revision}`; 409 se la mossa non è un blunder o se nel frattempo la partita è stata annullata) e il server annota la semimossa nella colonna `blunder_seen` di `games`. Se poi annulli fino a quella mossa («Annulla ultima mossa» o «Ricomincia partita» che torna lì), la posizione entra in `assistedPlies`: la mossa giocata al suo posto è assistita (💡 in Rivedi, esclusa dalla qualità delle decisioni), come dopo «Suggerisci mossa». Un annullamento consuma i segni dalle semimosse annullate in poi; annullare una mossa successiva non segna niente.
- **Finestra.** Il tasto rosso **⚠ Perché è un blunder**, sotto la scacchiera, apre una finestra spostabile con la mossa, la valutazione prima → dopo e quanto perdi, la frase, l'alternativa e la scacchiera di analisi descritta sopra (**Dopo la tua mossa** / **Mossa migliore**). Il tasto sparisce alla mossa successiva, scorrendo le mosse già giocate o annullando la mossa.

Limiti: le due valutazioni vengono da ricerche brevi e separate, non dal confronto della revisione (`compare_candidates`, fino a 60.000 nodi con MultiPV 3): vicino a 3,00 il giudizio in partita e quello di Rivedi possono differire. Aprire la spiegazione mostra la confutazione prima che l'avversario risponda, se non ha ancora mosso.

## Come funziona

`backend/explain.py`, chiamato da `insights.compare`, senza LLM e senza nuove ricerche del motore: usa le due varianti già salvate (la mossa giocata e la migliore) e controlla la scacchiera con regole fisse.

| Motivo | Quando viene dichiarato |
|---|---|
| Matto contro | Stockfish trova un matto dopo la mossa; se il re è chiuso sulla traversa dai propri pezzi lo dice |
| Matto non visto | La migliore alternativa dava matto, la mossa giocata no |
| Pezzo in presa | La risposta cattura un pezzo e lo scambio statico (SEE) le fa guadagnare materiale. Non se la mossa aveva appena preso un pezzo di valore uguale o maggiore e la variante non perde materiale: è un cambio (dal 23 dicembre 2026; prima di 12. Qxe7+ Nxe7 nella #291 si leggeva «la donna in e7 non è difesa») |
| Difesa tolta | Il pezzo catturato era difeso dal pezzo appena spostato |
| Minaccia non parata | Lo stesso pezzo era già catturabile prima della mossa |
| Linea aperta | La mossa ha liberato la linea su cui avviene la cattura, oppure la ripresa naturale la libera: «7. b4 Bxb4 8. axb4 Qxa1», il pedone a3 riprende e apre la colonna alla donna, che cattura la torre |
| Attacco di scoperta che vince su una forchetta | La risposta attacca due pezzi, ma sposta anche un pezzo che copriva un pezzo da almeno 3 che la variante perde davvero, e che vale più dei pezzi attaccati (re escluso): conta la scoperta. Partita #16, 15. Qxd3 Bxf2+: attacca re e torre, ma il punto è che l'alfiere esce dalla colonna d e la donna in d8 prende la donna in d3. Prima del 24 novembre 2026 si chiamava «attacco doppio», e il tutor ne ricavava una spiegazione sbagliata («la donna in d1 copriva f2») |
| Forchetta o attacco doppio | La risposta attacca almeno due pezzi indifesi, più preziosi dell'attaccante, o il re; non se quel pezzo ha appena catturato e la variante lo riprende subito |
| In presa dopo il cambio | La risposta avvia un cambio alla pari (pezzi di uguale valore, ripreso subito) e poi l'avversario cattura un altro pezzo da almeno 3 rimasto attaccato: la frase dice quale, chi lo prende e perché non basta riprendere (indifeso, difensore inchiodato, chi cattura vale meno). Se la mossa migliore lo toglie dalla presa, la seconda frase lo dice. Partita #125, 11. Qe3 Qxe3+ 12. Bxe3 cxb5: fino al 23 dicembre 2026 si leggeva «attacco doppio» della donna, che però viene ripresa subito |
| Infilata | La risposta dà scacco e dietro il re c'è un pezzo da almeno 3 |
| Pezzo intrappolato | Il pezzo è attaccato, si perde dov'è e ogni casa legale lo perde ugualmente (anche dopo due mosse avversarie) |
| Attacco di scoperta, inchiodatura | La risposta scopre un attacco o inchioda al re un pezzo che non si può più salvare |
| Promozione, perdita di materiale | La variante perde materiale senza un motivo più preciso: dice cosa perdi e cosa prendi |
| Occasione mancata | La mossa non perde materiale, ma la migliore ne vince almeno 2 punti (e almeno 2 più della giocata, oppure la giocata ne guadagna al massimo 1): la frase dice cosa si poteva vincere, la seconda frase con quale mossa; la scacchiera della variante si apre sulla mossa migliore. Se la mossa migliore era una forchetta con scacco, la seconda frase dice quale pezzo attacca. Prima di questo caso, l'occasione persa finiva in «Svantaggio di posizione» con indicatori estranei (partita #102, 5. Nf3 invece di 5. d3, che vince il cavallo in e4) |
| Pezzo inchiodato | La variante non perde materiale, ma la risposta inchioda al re un pezzo (non un pedone) che resta attaccato da più pezzi di quanti lo difendono: la frase lo dice e riporta il resto della linea, cioè quanto costa salvarlo, con i pedoni doppiati o isolati che lascia alla fine e che la linea migliore non lascia. Partita #142, 10. Nc3: «10… Bb4 inchioda il cavallo in c3 al re: è attaccato da due pezzi e difeso da uno solo… 11. a3 Bxc3+ 12. bxc3 … e ti restano pedoni doppiati in colonna c e un pedone isolato in a3»; prima riportava solo la linea di Stockfish |
| Re esposto | Almeno due scacchi avversari che non sono semplici cambi |
| Attacco permesso (`reply`) | La risposta, che non è una cattura e non perde il pezzo che muove, attacca un pezzo da almeno 3 che prima non era in presa, oppure minaccia matto in una mossa. Solo se con la mossa migliore la stessa risposta non otteneva la stessa cosa, e se la variante lo conferma (il pezzo si sposta, l'attaccante viene preso o il pezzo cade). Partita #277, 5. Nxf7 Qh4 |
| Idea non vista (`missed_idea`) | Che cosa faceva subito la mossa migliore, e la giocata no: prendeva un pezzo o un pedone guadagnandoci (scambio statico e materiale a fine variante), dava uno scacco che toglie l'arrocco, minacciava matto in una mossa, attaccava un pezzo da almeno 3 con la stessa conferma della variante. La scacchiera si apre sulla mossa migliore. Partite #289, 4. Nf3 (Qh5+) e #279, 8. c3 (Nxe5) |
| Cambio delle donne (`queens`) | La mossa porta subito al cambio delle donne (entro la ripresa), la linea migliore le tiene entrambe e vi dà scacco con la donna; il re avversario non ha pedoni davanti, il tuo ne ha almeno due; la linea giocata non vale meno materiale. Partita #301, 20. Qxd5 invece di 20. cxd5 |
| Svantaggio di posizione | Nessuna perdita di materiale: arrocco mancato o re meno protetto, pedone passato concesso, pedoni isolati o doppiati, oppure un cavallo, un alfiere o una torre con al massimo 3 case, almeno 3 in meno che dopo la mossa migliore: la frase nomina il pezzo e i due numeri. La donna non conta: averla attiva presto non è un pregio. Da 1,80 di perdita in su la frase avverte che la differenza da sola non spiega tutto, e il numero di case non viene più indicato (dal 24 dicembre 2026: nella #303, 14. e6, sembrava una ragione arbitraria); senza altre differenze il motivo è «Nessuna regola semplice» |
| Nessuna regola semplice (`engine`) | Nessuno dei casi precedenti è verificato: il testo lo dice e la seconda frase nomina solo la mossa preferita; le linee si vedono con **Mostra** |

Sui 72 errori difficili (gialli) delle partite dalla #250 alla #292, i motivi concreti sono passati da 30 a 45; 7 restano «svantaggio di posizione» e 20 «nessuna regola semplice».

Quando la variante perde un pezzo (cavallo, alfiere, torre o donna), intrappolato, scoperta e inchiodatura si cercano solo fra i pezzi di quel tipo: un cavallo inchiodato che la variante poi salva non è la causa di una torre persa.

I motivi tattici richiedono che la variante perda almeno 2 punti di materiale rispetto all'alternativa (1 basta per pezzo in presa, difesa tolta, minaccia non parata e linea aperta: un pedone preso subito è una ragione), oppure che la variante si fermi subito dopo la risposta con una perdita di almeno 1,50: una forchetta parata da un controattacco non viene dichiarata. Il materiale a fine variante conta anche la ripresa ancora in sospeso sull'ultima casa (scambio statico): una linea che si ferma a metà di un cambio, come «Nd5 Bxd5» prima di riprendere, non sembra una perdita e non nasconde il pezzo perso dall'altra variante. Una seconda frase indica l'alternativa: «Con Rxa8+ vincevi una torre» se vinceva materiale, altrimenti la linea preferita da Stockfish. «Vincevi» si dice solo se la linea migliore vince più della giocata: se il guadagno è uguale la frase dice che il materiale è lo stesso con le due mosse (dal 24 dicembre 2026; nella #301 si leggeva «Con cxd5 vincevi un cavallo», che si riprendeva anche con Qxd5). La migliore è presentata come il colpo da trovare solo se stacca tutte le altre scelte di Stockfish dell'analisi (`stockfishCandidates`, MultiPV 3) di almeno 5 punti di punteggio atteso (`explain.UNIQUE`, idea dal paper Queen): se una seconda mossa, diversa da quella giocata, le arriva più vicino, la frase dice «Stockfish preferisce Rxa8+: … Quasi altrettanto buona era Ra7: non c’era un solo colpo da trovare» e **Mostra** non parte dalla linea migliore. Le spiegazioni già salvate si ricalcolano alla lettura (`insights.VERSION` 16). Le linee nel testo sono riportate per intero, più la ripresa in sospeso sull'ultima casa quando conviene. Stockfish restituisce al massimo 8 semimosse; se alla fine della linea la sua mossa successiva è una cattura o uno scacco, la linea si allunga di due semimosse, fino a sei volte (`Evaluator.settle`, 10.000 nodi per controllo; idea dal paper Queen, arXiv 2610.03695): così non si ferma a metà di uno scambio. Vale per le nuove analisi e i nuovi confronti, non per le varianti già salvate: il materiale citato è contato su tutta la linea, quindi ogni cattura che lo compone compare nel testo e nella riproduzione. I pezzi dello stesso tipo presi da entrambe le parti si compensano: con «7. dxc7 Qxd1+ 8. Kxd1» le donne si scambiano e la frase dice «vincevi tre pedoni», non «una donna e tre pedoni».

Il risultato sta nel campo `explanation` dell'insight (`motif`, `title`, `text`, `better`, `focus`, `fen`, `line`, `bestLine`). Con `insights.VERSION` (ora 16) le analisi già salvate ricevono la spiegazione in lettura, senza riscrivere l'archivio. Il tutor DeepSeek riceve la frase insieme agli altri fatti.

## Limiti

- La variante di Stockfish è a budget limitato e lunga 8 semimosse, più al massimo 12 di catture e scacchi: una confutazione più profonda e tranquilla finisce in «perdita di materiale» o in «Nessuna regola semplice».
- Lo scambio statico ignora inchiodature e scacchi durante la sequenza di catture.
- Sovraccarico, deviazione, adescamento, zugzwang e fortezze non sono riconosciuti.
- «Non ha case sicure» parla solo delle mosse del pezzo: non esclude difese indirette come un controattacco.

## Verifiche

```bash
.venv/bin/python -m pytest tests/test_explain.py tests/test_live_blunder.py -q
cd web && npm run build && npx playwright test tests/insights.spec.ts tests/blunder-alert.spec.ts tests/conversion.spec.ts
```

I test backend coprono donna in presa, difesa tolta, minaccia non parata, forchetta di cavallo con alternativa vincente, alfiere intrappolato lentamente, matto sulla traversa, matto mancato, occasione mancata (5. Nf3 della partita #102), la ripresa che apre la colonna alla torre (7. b4 della partita #106, prima descritta come cavallo intrappolato), svantaggio di posizione, una variante interrotta a metà di un cambio (Ba4 di una partita reale, che perde il cavallo), il caso senza regola semplice, idea non vista (scacco, pedone, attacco), attacco permesso, un pedone perso subito, il pezzo con poche case, il cambio delle donne contro un re scoperto (20. Qxd5 della partita #301), una linea migliore che vince la donna alla settima semimossa, lo scambio delle donne con ripresa in sospeso (4. d5 di una partita reale) e mosse senza spiegazione. Il test browser seleziona `3. Qxe5+` nel riepilogo e nella revisione passo passo, controlla la frase e scorre la variante; un secondo test trasforma la stessa spiegazione nel caso «Nessuna regola semplice» e controlla che la finestra parta dalla linea migliore, la riproduzione automatica, la pausa e le frecce; un terzo la trasforma in «Occasione mancata» e controlla che la scacchiera si apra sulla mossa migliore.
