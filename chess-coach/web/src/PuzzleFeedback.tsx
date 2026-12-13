import { useEffect, useRef } from 'react'
import type { Attempt, Practice } from './types'
import { ShowLine } from './MistakeExplanation'

export default function PuzzleFeedback({fen,attempt,busy,ready,hasNext,onNext,onRestart,onPlayFrom,onPlayAfter,motionMessage,comparing,canRestart=true,practice,onPractice}:{fen?:string;attempt:Attempt|null;busy:boolean;ready:boolean;hasNext:boolean;onNext:()=>void;onRestart:()=>void;onPlayFrom?:{label:string;play:()=>void};onPlayAfter?:{label:string;play:()=>void};motionMessage?:string|null;comparing?:boolean;canRestart?:boolean;practice?:Practice|null;onPractice?:()=>void}){
  const feedback=useRef<HTMLElement>(null)
  // Only scroll when the message is off screen (phones): on desktop the board must not move.
  useEffect(()=>{const r=feedback.current?.getBoundingClientRect();if(attempt&&r&&(r.bottom>innerHeight||r.top<0))feedback.current?.scrollIntoView({block:'nearest',behavior:'smooth'})},[attempt])
  const checking=busy&&!attempt?.closed&&!motionMessage
  // practice: undefined outside free practice, null before its first move.
  if(practice!==undefined&&attempt?.closed)return <section ref={feedback} className={`puzzle-feedback ${practice?.success?'solved':practice?'retry':''}`} aria-label="Esito del puzzle">
    <div role="status" aria-live="polite" aria-atomic="true"><h3>{busy&&!motionMessage?'Verifica della mossa…':practice?.success?`✓ ${practice.san}: mossa corretta`:practice?`↻ ${practice.san}: c’è di meglio`:'↺ Pratica dalla posizione iniziale'}</h3>
      <p>{motionMessage||(practice?.success?'Puoi ricominciare quante volte vuoi.':'Muovi un pezzo: Stockfish verifica la mossa. La pratica non conta per i ripassi.')}</p></div>
    <div className="puzzle-next"><button disabled={busy} onClick={onPractice}>↺ Riprova da capo</button>{hasNext&&<button className="primary" disabled={busy} onClick={onNext}>Prossimo puzzle →</button>}</div>
    {onPlayFrom&&<button className="play-from" disabled={busy} title="Nuova partita contro Maia dalla posizione iniziale del puzzle" onClick={onPlayFrom.play}>{onPlayFrom.label}</button>}
  </section>
  // A rejected move that still mates misses a quicker mate: its line is shown whole, up to the mate, never as a refutation.
  const slower=attempt&&!attempt.success?attempt.slowerMate??null:null
  // A rejected move that stays won only misses a mate: its line is a continuation, not a refutation (puzzle 33-22B).
  const missed=attempt&&!attempt.success&&!slower?attempt.missedMate??null:null
  const line=slower?slower*2-1:4
  const title=checking?(ready?'Verifica della mossa…':'Preparazione del puzzle…'):attempt?.success?'✓ Mossa corretta!':attempt?.closed?'Soluzione mostrata':attempt?'↻ Mossa da migliorare':'Trova una buona mossa'
  return <section ref={feedback} className={`puzzle-feedback ${attempt?.success?'solved':attempt&&!attempt.closed?'retry':''}`} aria-label="Esito del puzzle">
    <div role="status" aria-live="polite" aria-atomic="true"><h3>{title}</h3><p>{motionMessage||(checking?'Attendi un momento.':attempt?.success?(comparing?'Posizione iniziale: in bianco la mossa giocata in partita, in rosso la scelta di Maia.':'La scacchiera mostra la tua mossa.'):attempt?.closed?'Sulla scacchiera la soluzione; non conta come risolto.':attempt?'La scacchiera è tornata alla posizione iniziale: prova un’altra mossa.':'Muovi un pezzo: Stockfish verificherà la tua scelta.')}</p></div>
    {attempt?.success&&attempt.alternative&&<p className="puzzle-alternative" role="note">Regge: entro tre mosse non perde nulla. Stockfish preferiva <b>{attempt.alternative}</b>, ma la differenza si vede solo molto più avanti.</p>}
    {slower&&attempt&&!attempt.closed&&!attempt.repeated&&<p className="puzzle-slower-mate" role="note">Anche <b>{attempt.actual?.san[0]}</b> dà matto, in {slower} mosse: qui però ce n’è uno più rapido. Cercalo.</p>}
    {missed&&attempt&&!attempt.closed&&!attempt.repeated&&<p className="puzzle-slower-mate" role="note">Anche <b>{attempt.actual?.san[0]}</b> vince: qui però c’è un matto in {missed}. Cercalo.</p>}
    {attempt?.repeated&&!attempt.success&&<div className="puzzle-repeated" role="note"><p><b>↻ Idea già provata.</b> Avevi giocato {attempt.repeated.san} in questa posizione anche il {new Date(attempt.repeated.at).toLocaleDateString('it-IT')}{attempt.repeated.sessions>1?` (in ${attempt.repeated.sessions} sessioni precedenti)`:''}. {slower?`Dà matto anche questa, in ${slower} mosse, ma qui ce n’è uno più rapido: cercalo.`:missed?`Vince anche questa, ma qui c’è un matto in ${missed}: cercalo.`:'Prima di riprovare, chiediti perché non funziona: qual è la risposta dell’avversario?'}</p>
      {attempt.actual?.san[1]&&<details open><summary>{slower?`Il matto in ${slower} con ${attempt.repeated.san}`:missed?`Come continua ${attempt.repeated.san}`:'La risposta che la confuta'}</summary><p className="variation">{attempt.actual.san.slice(0,line).join(' ')}{fen&&!!attempt.actual.pv.length&&<> <ShowLine fen={fen} line={attempt.actual.pv.slice(0,line)} title={slower?`Il matto in ${slower} con ${attempt.repeated.san}`:missed?`Come continua ${attempt.repeated.san}`:`Perché ${attempt.repeated.san} non funziona`}/></>}</p></details>}<small>Il puzzle tornerà più spesso finché l’idea non sparisce.</small></div>}
    {attempt?.closed&&<small className="feedback-note">{attempt.scheduled?'Primo tentativo senza aiuti: tolto dai puzzle da ripassare.':new Date(attempt.dueAt).getTime()>Date.now()?'Prossimo ripasso già programmato.':'Il puzzle resta nella lista da ripassare: una ripetizione anticipata è pratica.'}</small>}
    {attempt?.closed&&<div className="puzzle-next">{hasNext?<button className="primary" disabled={busy} onClick={onNext}>Prossimo puzzle →</button>:<><p>Non ci sono altri puzzle in questa sessione.</p>{canRestart?<button disabled={busy} onClick={onRestart}>Ricomincia gli esercizi</button>:<p>Hai completato tutti i puzzle da ripassare.</p>}</>}</div>}
    {attempt?.closed&&onPractice&&<button disabled={busy} title="Riporta la scacchiera alla posizione iniziale per riprovare: non conta per i ripassi" onClick={onPractice}>↺ Riprova da capo</button>}
    {attempt?.closed&&onPlayFrom&&<button className="play-from" disabled={busy} title="Nuova partita contro Maia dalla posizione iniziale del puzzle" onClick={onPlayFrom.play}>{onPlayFrom.label}</button>}
    {attempt?.success&&onPlayAfter&&<button className="play-from" disabled={busy} title="Nuova partita contro Maia dalla posizione dopo la tua mossa: risponde subito Maia" onClick={onPlayAfter.play}>{onPlayAfter.label}</button>}
  </section>
}
