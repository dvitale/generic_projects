import {useEffect,useState} from 'react'
import Board from './Board'
import InfoNote from './InfoNote'
import {api} from './api'
import {useBoardOrientation} from './boardFlip'
import {LineReplay,type Explanation} from './MistakeExplanation'
import type {Color} from './types'

type Outcome='punished'|'sensed'|'missed'|'trusted'|'false_alarm'
interface Summary {answered:number;dangers:number;sound:number;punished:number;sensed:number;missed:number;trusted:number;false_alarm:number}
interface Question {id:string;fen:string;color:Color;move:string;label:string;afterFen:string;replies:string[]}
interface Answer {outcome:Outcome;right:boolean;safe:boolean;before:string;after:string;reply:string|null;replyScore:string|null;bestReply:string|null;explanation:Explanation|null;why?:string|null;gameId:string;ply:number;number:number|null;summary:Summary}

function verdict(a:Answer){
  if(a.outcome==='punished')return `✓ Giusto: non è sicura, e ${a.reply} la punisce.`
  if(a.outcome==='sensed')return `Hai sentito il pericolo, ma ${a.reply} non basta: la punizione è ${a.bestReply}.`
  if(a.outcome==='missed')return `✗ Non è sicura: ${a.bestReply} la punisce.`
  if(a.outcome==='trusted')return '✓ Giusto: è sicura.'
  return `✗ Falso allarme: la mossa è sicura. Dopo ${a.reply} la valutazione è ${a.replyScore}.`
}

function Totals({data}:{data:Summary}){
  return <p className="footnote">Ultime {data.answered} risposte · mosse pericolose: {data.punished}/{data.dangers} punite{data.sensed>0&&`, ${data.sensed} solo intuite`} · mosse sicure: {data.trusted}/{data.sound} riconosciute.</p>
}

/** «È sicura?»: a move from your games, good or bad. If it is not safe, play the reply that punishes it. */
export default function SafetyCheck({onReview}:{onReview:(gameId:string,ply:number)=>void}){
  const [summary,setSummary]=useState<Summary|null>(null),[asked,setAsked]=useState<Question|null>(null)
  const [punishing,setPunishing]=useState(false),[answer,setAnswer]=useState<Answer|null>(null)
  const [busy,setBusy]=useState(false),[error,setError]=useState('')
  const orientation=useBoardOrientation(asked?.color??'w')
  useEffect(()=>{api<Summary>('/safety/summary').then(setSummary).catch(e=>setError(e.message))},[])
  async function next(){
    setBusy(true);setError('')
    try{setAsked(await api<Question>('/safety/next',{}));setAnswer(null);setPunishing(false)}
    catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  async function send(safe:boolean,reply?:string){
    if(!asked||answer||busy)return
    setBusy(true);setError('')
    try{const result=await api<Answer>(`/safety/${asked.id}/answer`,{safe,reply});setAnswer(result);setSummary(result.summary)}
    catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  const totals=summary&&summary.answered>0&&<Totals data={summary}/>
  if(!asked)return <section className="panel visualization-intro"><span className="eyebrow">PRIMA DI MUOVERE</span><h2>È sicura?</h2>
    <p>Vedi una posizione e una mossa delle tue partite. Decidi se è sicura, cioè se dopo non perdi pezzi e non prendi matto. Se non lo è, gioca tu la risposta dell’avversario che la punisce: uno scacco, una cattura o un matto.</p>
    <p>Alcune mosse sono buone: non dare per scontato il pericolo.</p>
    <p>Un cambio alla pari è sicuro se dopo non perdi altro: conta quello che prendi e quello che perdi, poi guarda se resta un tuo pezzo attaccato.</p>
    {error&&<p role="alert">{error}</p>}
    <button className="primary" disabled={busy} onClick={()=>void next()}>{busy?'Preparo la posizione…':'Inizia →'}</button>{totals}
    <InfoNote summary="Quali mosse ti propongo"><p>Le mosse pericolose sono tuoi blunder (almeno 20 punti di punteggio atteso persi, o un matto concesso) puniti subito da una cattura o da uno scacco, che ti fanno perdere materiale a cambi finiti o prendere matto. Le mosse sicure perdono meno di 5 punti e nessun materiale, e lasciano comunque all’avversario una cattura o uno scacco da controllare. Le due specie hanno la stessa probabilità; in partita le mosse pericolose sono molte meno.</p><p>Un cambio alla pari che perde solo un’occasione migliore, o lascia una posizione peggiore, non viene proposto: è un errore, ma non si vede contando i pezzi.</p><p>Una risposta sbagliata torna dopo almeno un giorno.</p></InfoNote>
  </section>
  const playedShown=punishing||!!answer
  return <div className="training-layout layout-prevention visualization">
    <section className="board-column">
      <div className="player-row"><div className="player-info"><strong>{playedShown?`Dopo ${asked.label}`:'La posizione'}</strong><small>{answer?'Risposta registrata':punishing?`Muovi per ${asked.color==='w'?'il Nero':'il Bianco'}`:`Tocca ${asked.color==='w'?'al Bianco':'al Nero'}, il tuo colore`}</small></div></div>
      <Board fen={playedShown?asked.afterFen:asked.fen} orientation={orientation} interactive={punishing&&!answer&&!busy} legalMoves={punishing&&!answer?asked.replies:[]} onMove={m=>void send(false,m)}
        lastMove={playedShown?asked.move:undefined} analysisArrows={playedShown?[]:[{move:asked.move,source:'played',rank:0}]}/>
    </section>
    <aside className="coach-column">
      <section className="panel visualization-question" aria-label="Domanda">
        <span className="eyebrow">PRIMA DI MUOVERE</span>
        <h3>Stai per giocare {asked.label}. È sicura?</h3>
        {!answer&&(punishing?<><p>Gioca sulla scacchiera la risposta che la punisce.</p><button disabled={busy} onClick={()=>setPunishing(false)}>← Ci ripenso</button></>
          :<><p className="muted">Controlla scacchi, catture e minacce dell’avversario dopo la mossa.</p><div className="visualization-options" role="group" aria-label="Risposte"><button disabled={busy} onClick={()=>void send(true)}>Sì, è sicura</button><button disabled={busy} onClick={()=>setPunishing(true)}>No, c’è una punizione</button></div></>)}
        {answer&&<><div role="status" className={answer.right?'notice':'alert'}><b>{verdict(answer)}</b></div>
          <p>Con la mossa migliore <strong>{answer.before}</strong>, dopo {asked.label} <strong>{answer.after}</strong>.</p>
          {answer.why&&<p>{answer.why}</p>}
          {answer.explanation&&<><p>{answer.explanation.text}</p>{answer.explanation.better&&<p className="muted">{answer.explanation.better}</p>}<LineReplay key={asked.id} explanation={answer.explanation}/></>}
          <button className="primary full" disabled={busy} onClick={()=>void next()}>{busy?'Preparo la posizione…':'Prossima mossa →'}</button>
          <button className="full" onClick={()=>onReview(answer.gameId,answer.ply)}>Rivedi nella partita {answer.number!==null?`#${answer.number}`:''}</button></>}
        {error&&<p role="alert">{error}</p>}
        {totals}
      </section>
    </aside>
  </div>
}
