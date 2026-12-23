import {useEffect,useState} from 'react'
import {api} from './api'

export type Serious={level:number;points:number;played:number;moved:'up'|'down'|null;window:number;needed:number;ladder:number[];rule:string|null;last:{id:string;number:number|null;state:'analyzing'|'cause'|'done';cause:Cause|null;error:{ply:number;label:string;before:string;after:string;reply:string|null;fen:string;move:string;replyMove:string|null;mark:'missedMate'|'hard'|'blunder'|'error';color:'w'|'b'}|null}|null;open:{id:string;number:number|null;elo:number}|null;levels:{level:number;games:number;wins:number;draws:number;losses:number;analyzed:number;errors:number;overlooked:number}[]}
type Cause='threat'|'calculation'|'alternative'|'plan'
const causes:[Cause,string][]=[['threat','Non ho visto la minaccia'],['calculation','Ho calcolato male'],['alternative','Non avevo visto l’alternativa migliore'],['plan','Non sapevo cosa fare']]
const it=(n:number)=>String(n).replace('.',',')

/** Results of the serious games and the level proposed from them; `key` changes when a game starts, ends or is analysed. */
export function useSerious(active:boolean,key:string){
  const [data,setData]=useState<Serious|null>(null)
  useEffect(()=>{
    if(!active)return
    let stale=false
    api<Serious>('/serious').then(d=>{if(!stale)setData(d)}).catch(()=>{/* The free game stays available. */})
    return()=>{stale=true}
  },[active,key])
  return [data,setData] as const
}

/** After a serious game that was not won: the move that decided it and, in one click, why. The answer picks the rule for the next one. */
export function SeriousCorrection({data,onData,onReview,onBoard}:{data:Serious;onData:(data:Serious)=>void;onBoard:boolean;onReview:(id:string,ply:number)=>void}){
  const [error,setError]=useState(''),last=data.last
  if(!last?.error)return null
  const {ply,label,before,after,reply}=last.error
  const choose=(cause:Cause)=>api<Serious>(`/games/${last.id}/cause`,{cause}).then(d=>{setError('');onData(d)}).catch(e=>setError(e.message))
  return <section className="panel serious-correction" tabIndex={-1} aria-label="Errore decisivo"><span className="eyebrow">PARTITA SERIA{last.number!==null&&` #${last.number}`}</span><h3>La mossa che ha deciso: {label}</h3>
    <p>{reply&&<>Risposta: <strong>{reply}</strong>. </>}Da {before} a {after}.{onBoard&&` Sulla scacchiera vedi la tua mossa${reply?' e, con la freccia, la risposta':''}.`}</p>
    <p><strong>{last.cause?'Motivo indicato:':'Perché l’hai giocata? Scegli il motivo per completare la partita di oggi:'}</strong></p>
    <div className="chip-row" role="group" aria-label="Motivo dell’errore">{causes.map(([value,name])=><button key={value} className="chip" aria-pressed={last.cause===value} onClick={()=>void choose(value)}>{name}</button>)}</div>
    {last.cause&&data.rule&&<p role="status">Regola per la prossima partita: <strong>{data.rule}</strong></p>}
    {error&&<p role="alert">{error}</p>}
    <button className="quiet" onClick={()=>onReview(last.id,ply)}>Rivedi la mossa →</button>
  </section>
}

/** Setup of a serious game: the proposed level with its reason, and the results by level. */
export default function SeriousSetup({data,level,onLevel,current,disabled,onResume}:{data:Serious|null;level:number;onLevel:(level:number|null)=>void;current?:string;disabled:boolean;onResume:(id:string)=>void}){
  if(!data)return <p role="status">Caricamento dei risultati…</p>
  return <div className="serious-setup">
    <p className="muted">Niente barra, suggerimenti, avvisi o annullamenti. Maia non propone di abbandonare: il vantaggio va convertito. Analisi e aiuti si aprono alla fine.</p>
    {data.open&&data.open.id!==current&&<div className="level-change" role="status"><span>Hai una partita seria in corso, livello {data.open.elo}: finiscila prima di iniziarne un’altra.</span><button disabled={disabled} onClick={()=>onResume(data.open!.id)}>Riprendi la partita</button></div>}
    {data.rule&&<p className="serious-rule">Prima di ogni mossa: <strong>{data.rule}</strong></p>}
    <div className="field-label">Livello di Maia <strong>{level}</strong></div>
    <div className="chip-row" role="group" aria-label="Livello della partita seria">{data.ladder.map(value=><button key={value} className="chip" aria-pressed={level===value} onClick={()=>onLevel(value===data.level?null:value)}>{value}</button>)}</div>
    <p className="serious-proposal"><strong>Livello proposto: {data.level}.</strong> {data.moved==='up'?'Hai superato il livello precedente. ':data.moved==='down'?'Un gradino più in basso, per giocare partite equilibrate. ':''}{data.played?`Hai ${it(data.points)} punti in ${data.played} ${data.played===1?'partita':'partite'}: con`:'Con'} {data.needed} punti nelle ultime {data.window} sali; se ne prende {data.needed} Maia, scendi.{level!==data.level&&` Se giochi a ${level}, il conto riparte da lì.`}</p>
    {data.levels.length>0&&<table className="review-table serious-results"><caption className="sr-only">Risultati delle partite serie per livello</caption>
      <thead><tr><th>Livello</th><th>Vinte · patte · perse</th><th title="Errori alla tua portata e matti mancati, nelle partite analizzate: quelli difficili non contano">Errori a partita</th></tr></thead>
      <tbody>{data.levels.map(l=><tr key={l.level}><td>{l.level}</td><th>{l.wins} · {l.draws} · {l.losses}</th><td>{l.analyzed?it(Math.round(10*l.errors/l.analyzed)/10):'—'}</td></tr>)}</tbody></table>}
    {data.levels.some(l=>l.overlooked>0)&&<p className="footnote">Errori puniti su un pezzo che l’ultima mossa di Maia aveva appena messo sotto pressione: {data.levels.filter(l=>l.analyzed).map(l=>`${l.overlooked} in ${l.analyzed} ${l.analyzed===1?'partita':'partite'} a ${l.level}`).join(' · ')}.</p>}
  </div>
}
