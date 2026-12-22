import {useEffect,useState} from 'react'
import {api} from './api'

export type Serious={level:number;points:number;played:number;moved:'up'|'down'|null;window:number;needed:number;ladder:number[];open:{id:string;number:number|null;elo:number}|null;levels:{level:number;games:number;wins:number;draws:number;losses:number;analyzed:number;errors:number}[]}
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
  return data
}

/** Setup of a serious game: the proposed level with its reason, and the results by level. */
export default function SeriousSetup({data,level,onLevel,current,disabled,onResume}:{data:Serious|null;level:number;onLevel:(level:number|null)=>void;current?:string;disabled:boolean;onResume:(id:string)=>void}){
  if(!data)return <p role="status">Caricamento dei risultati…</p>
  return <div className="serious-setup">
    <p className="muted">Niente barra, suggerimenti, avvisi o annullamenti. Maia non propone di abbandonare: il vantaggio va convertito. Analisi e aiuti si aprono alla fine.</p>
    {data.open&&data.open.id!==current&&<div className="level-change" role="status"><span>Hai una partita seria in corso, livello {data.open.elo}: finiscila prima di iniziarne un’altra.</span><button disabled={disabled} onClick={()=>onResume(data.open!.id)}>Riprendi la partita</button></div>}
    <div className="field-label">Livello di Maia <strong>{level}</strong></div>
    <div className="chip-row" role="group" aria-label="Livello della partita seria">{data.ladder.map(value=><button key={value} className="chip" aria-pressed={level===value} onClick={()=>onLevel(value===data.level?null:value)}>{value}</button>)}</div>
    <p className="serious-proposal"><strong>Livello proposto: {data.level}.</strong> {data.moved==='up'?'Hai superato il livello precedente. ':data.moved==='down'?'Un gradino più in basso, per giocare partite equilibrate. ':''}{data.played?`Hai ${it(data.points)} punti in ${data.played} ${data.played===1?'partita':'partite'}: con`:'Con'} {data.needed} punti nelle ultime {data.window} sali; se ne prende {data.needed} Maia, scendi.{level!==data.level&&` Se giochi a ${level}, il conto riparte da lì.`}</p>
    {data.levels.length>0&&<table className="review-table serious-results"><caption className="sr-only">Risultati delle partite serie per livello</caption>
      <thead><tr><th>Livello</th><th>Vinte · patte · perse</th><th title="Errori rilevanti e matti mancati, nelle partite analizzate">Errori a partita</th></tr></thead>
      <tbody>{data.levels.map(l=><tr key={l.level}><td>{l.level}</td><th>{l.wins} · {l.draws} · {l.losses}</th><td>{l.analyzed?it(Math.round(10*l.errors/l.analyzed)/10):'—'}</td></tr>)}</tbody></table>}
  </div>
}
