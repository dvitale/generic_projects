import InfoNote from './InfoNote'

export type Pace={games:number;quickSeconds:number;few:number;bands:{label:string;decisions:number;lapses:number}[]}
export type Returned={few:number;levels:{elo:number;games:number;errors:number;returned:number}[]}
const few=(cases:number,limit:number)=>cases>0&&cases<limit&&<small className="muted"> pochi casi</small>

/** Progressi: what the result of a game hides — the lapses played at once and the errors Maia gave back. */
export default function HabitsProgress({pace,returned}:{pace:Pace;returned:Returned}){
  const lapses=pace.bands.reduce((n,b)=>n+b.lapses,0),games=pace.games===1?'nell’ultima partita':`nelle ultime ${pace.games} partite`
  const errors=returned.levels.reduce((n,l)=>n+l.errors,0),back=returned.levels.reduce((n,l)=>n+l.returned,0)
  return <>
    <section className="panel" aria-label="Errori giocati di getto"><span className="eyebrow">TEMPO DI RIFLESSIONE</span><h2>Errori giocati di getto</h2>
      {!pace.games?<p>Nessuna partita analizzata con i tempi di mossa: si registrano in Gioca e nei Drill.</p>:<>
        <p>{lapses?<><b>{pace.bands[0].lapses} su {lapses}</b> fra errori alla tua portata e matti mancati giocati in meno di {pace.quickSeconds} secondi, {games} con i tempi.</>:`Nessun errore alla tua portata né matto mancato ${games} con i tempi.`}</p>
        <table className="habit-table"><thead><tr><th scope="col">Tempo sulla mossa</th><th scope="col">Decisioni</th><th scope="col">Errori</th><th scope="col">Ogni 100</th></tr></thead>
          <tbody>{pace.bands.map(b=><tr key={b.label}><th scope="row">{b.label}</th><td>{b.decisions}</td><td>{b.lapses}</td><td>{b.decisions?(100*b.lapses/b.decisions).toFixed(1):'—'}{few(b.decisions,pace.few)}</td></tr>)}</tbody></table>
        <InfoNote summary="Come si legge"><p>Il tempo è quello attivo sulla mossa, registrato in Gioca e nei Drill o letto dai PGN importati (<code>%emt</code>). Contano gli errori alla tua portata (almeno 1,80, con il danno che si vede subito) e i matti mancati in 1–2 mosse; gli errori difficili restano fuori. Le mosse giocate dopo un suggerimento e la sequenza iniziale dei drill sono escluse.</p>
          <p>Le mosse rapide sono in gran parte mosse facili: per questo la prima riga ha pochi errori ogni 100, e di quella riga conta il numero. Un errore arrivato in meno di {pace.quickSeconds} secondi è una mossa non guardata, non un calcolo sbagliato. Sotto i {pace.few} casi una riga dice poco. Vedi docs/tempo-ed-errori-restituiti.md.</p></InfoNote>
      </>}
    </section>
    <section className="panel" aria-label="Errori restituiti da Maia"><span className="eyebrow">PER LIVELLO DI MAIA</span><h2>Errori restituiti da Maia</h2>
      {!errors?<p>Nessun errore alla tua portata nelle partite contro Maia analizzate per intero.</p>:<>
        <p>A <b>{back} su {errors}</b> tuoi errori alla portata Maia ha risposto con un errore suo: il risultato di quelle partite non li mostra.</p>
        <table className="habit-table"><thead><tr><th scope="col">Livello</th><th scope="col">Partite</th><th scope="col">Tuoi errori</th><th scope="col">Restituiti</th><th scope="col">Quota</th></tr></thead>
          <tbody>{returned.levels.map(l=><tr key={l.elo}><th scope="row">Maia {l.elo}</th><td>{l.games}</td><td>{l.errors}</td><td>{l.returned}</td><td>{Math.round(100*l.returned/l.errors)}%{few(l.errors,returned.few)}</td></tr>)}</tbody></table>
        <InfoNote summary="Come si legge"><p>Solo partite contro Maia, libere, serie o importate da Maia online, con l’analisi di tutte le mosse, al livello con cui la partita è finita; drill e motore sperimentale sono esclusi. Un tuo errore alla portata è <b>restituito</b> quando la mossa successiva di Maia è a sua volta un errore: perde almeno 1,80, con la stessa franchigia di ±6,00 del resto dell’app. Non significa che il danno sia stato annullato del tutto.</p>
          <p>Una vittoria a un livello che restituisce molti errori vale meno di quanto sembra: prima di salire di livello guarda gli errori, non solo i punti. Sotto i {returned.few} errori una riga dice poco.</p></InfoNote>
      </>}
    </section>
  </>
}
