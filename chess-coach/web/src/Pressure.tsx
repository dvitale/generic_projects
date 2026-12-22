import {useEffect,useState} from 'react'
import Board from './Board'
import InfoNote from './InfoNote'
import {api} from './api'
import {useBoardOrientation} from './boardFlip'
import {LineReplay,type Explanation} from './MistakeExplanation'
import type {Color} from './types'

type Outcome='seen'|'partial'|'missed'|'calm'|'false_alarm'
interface Summary {answered:number;pressures:number;quiet:number;seen:number;partial:number;missed:number;calm:number;false_alarm:number}
interface Question {id:string;beforeFen:string;fen:string;color:Color;move:string;label:string;pieces:string[]}
interface Answer {outcome:Outcome;right:boolean;said:string[];targets:{square:string;from:string[];text:string}[];cost:{played:string;reply:string;before:string;after:string;explanation:Explanation|null}|null;gameId:string;ply:number;number:number|null;summary:Summary}

const verdicts:Record<Outcome,string>={seen:'✓ Visto tutto.',partial:'Ne hai vista una parte: guarda le frecce.',missed:'✗ Ti è sfuggita la nuova pressione: guarda le frecce.',calm:'✓ Giusto: nessun tuo pezzo ha un nuovo attaccante.',false_alarm:'✗ Falso allarme: l’ultima mossa non attacca nessun altro tuo pezzo.'}

/** «Cosa è cambiato?»: the opponent's last move in one of your games; tap the pieces it newly bears on, or say none. */
export default function Pressure({onReview}:{onReview:(gameId:string,ply:number)=>void}){
  const [summary,setSummary]=useState<Summary|null>(null),[asked,setAsked]=useState<Question|null>(null)
  const [picked,setPicked]=useState<string[]>([]),[answer,setAnswer]=useState<Answer|null>(null)
  const [busy,setBusy]=useState(false),[error,setError]=useState('')
  const orientation=useBoardOrientation(asked?.color??'w')
  useEffect(()=>{api<Summary>('/pressure/summary').then(setSummary).catch(e=>setError(e.message))},[])
  async function next(){
    setBusy(true);setError('')
    try{setAsked(await api<Question>('/pressure/next',{}));setAnswer(null);setPicked([])}
    catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  async function send(squares:string[]){
    if(!asked||answer||busy)return
    setBusy(true);setError('')
    try{const result=await api<Answer>(`/pressure/${asked.id}/answer`,{squares});setAnswer(result);setSummary(result.summary)}
    catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  const pick=(square:string|null)=>{if(square&&asked?.pieces.includes(square)&&!answer&&!busy)setPicked(p=>p.includes(square)?p.filter(s=>s!==square):[...p,square])}
  const totals=summary&&summary.answered>0&&<p className="footnote">Ultime {summary.answered} risposte · nuove pressioni: {summary.seen}/{summary.pressures} viste{summary.partial>0&&`, ${summary.partial} in parte`} · mosse tranquille: {summary.calm}/{summary.quiet} riconosciute.</p>
  if(!asked)return <section className="panel visualization-intro"><span className="eyebrow">LA SUA ULTIMA MOSSA</span><h2>Cosa è cambiato?</h2>
    <p>Vedi l’ultima mossa dell’avversario in una tua partita. Tocca i tuoi pezzi che ora hanno un attaccante in più, anche se sono difesi. Spesso non ce n’è nessuno: in quel caso rispondi «Niente».</p>
    <p>Conta anche la batteria: una torre che si mette dietro la donna aggiunge un attaccante.</p>
    {error&&<p role="alert">{error}</p>}
    <button className="primary" disabled={busy} onClick={()=>void next()}>{busy?'Preparo la posizione…':'Inizia →'}</button>{totals}
    <InfoNote summary="Perché questo esercizio"><p>Circa un tuo blunder su cinque, fra quelli puniti subito, cade su un pezzo che l’ultima mossa dell’avversario aveva appena messo sotto pressione. In partita nessuno ti avvisa, e nemmeno qui: metà delle mosse non cambia nulla.</p><p>Si contano gli attaccanti, non il loro valore: un pezzo può essere sotto pressione e restare ben difeso. Serve a sapere quale difensore non puoi spostare. Gli scacchi al re sono esclusi, perché si vedono da soli.</p><p>Una risposta sbagliata torna dopo almeno un giorno.</p></InfoNote>
  </section>
  return <div className="training-layout layout-prevention visualization">
    <section className="board-column">
      <div className="player-row"><div className="player-info"><strong>Dopo {asked.label}</strong><small>{answer?'Risposta registrata':`Giochi con ${asked.color==='w'?'il Bianco':'il Nero'}: tocca i tuoi pezzi`}</small></div></div>
      <Board fen={asked.fen} orientation={orientation} interactive={false} legalMoves={[]} onMove={()=>{}} lastMove={asked.move} highlights={answer?answer.targets.map(t=>t.square):picked}
        inspect={{square:null,onSelect:pick,labels:[]}} analysisArrows={answer?answer.targets.flatMap(t=>t.from.map(from=>({move:from+t.square,source:'maia' as const,rank:0}))):[]}/>
    </section>
    <aside className="coach-column">
      <section className="panel visualization-question" aria-label="Domanda">
        <span className="eyebrow">LA SUA ULTIMA MOSSA</span>
        <h3>{asked.label}. Quali tuoi pezzi hanno un nuovo attaccante?</h3>
        {!answer&&<><p className="muted" aria-live="polite">{picked.length?`Scelti: ${picked.join(', ')}. Tocca di nuovo per togliere.`:'Guarda le linee del pezzo mosso e quelle che ha aperto.'}</p>
          <div className="visualization-options" role="group" aria-label="Risposte"><button disabled={busy||picked.length>0} onClick={()=>void send([])}>Niente</button><button className="pressure-confirm" disabled={busy||!picked.length} onClick={()=>void send(picked)}>Conferma</button></div></>}
        {answer&&<><div role="status" className={answer.right?'notice':'alert'}><b>{verdicts[answer.outcome]}</b></div>
          {answer.targets.length>0&&<ul className="pressure-targets">{answer.targets.map(t=><li key={t.square}>{t.text}</li>)}</ul>}
          {answer.cost&&<><p>In partita hai giocato <strong>{answer.cost.played}</strong> e <strong>{answer.cost.reply}</strong> ti ha punito: da {answer.cost.before} a {answer.cost.after}.</p>
            {answer.cost.explanation&&<LineReplay key={asked.id} explanation={answer.cost.explanation}/>}</>}
          <button className="primary full" disabled={busy} onClick={()=>void next()}>{busy?'Preparo la posizione…':'Prossima mossa →'}</button>
          <button className="full" onClick={()=>onReview(answer.gameId,answer.ply)}>Rivedi nella partita {answer.number!==null?`#${answer.number}`:''}</button></>}
        {error&&<p role="alert">{error}</p>}
        {totals}
      </section>
    </aside>
  </div>
}
