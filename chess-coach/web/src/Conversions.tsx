import {useEffect,useState} from 'react'
import {api} from './api'
import InfoNote from './InfoNote'
import MiniBoard from './MiniBoard'
import type {Color} from './types'

type Outcome='active'|'won'|'assisted'|'missed'
type Item={id:string;number:number;elo:number;color:Color;fen:string;moveNumber:number;evaluation:string;drawn:boolean;tries:number;last:Outcome|null;converted:boolean}
type Catalog={items:Item[];total:number;converted:number}
const SHOWN=6

/** What a finished conversion is worth: the same words in the session, in the review and in the list. */
export const conversionVerdict:Record<Outcome,string>={active:'In corso',won:'Vantaggio convertito.',assisted:'Hai vinto, ma con un aiuto: riprova senza suggerimenti né annullamenti.',missed:'Vantaggio non convertito: riprova dalla stessa posizione.'}

export default function Conversions({disabled,refresh,onStart}:{disabled:boolean;refresh:string;onStart:(id:string)=>void}){
  const [data,setData]=useState<Catalog|null>(null),[error,setError]=useState(''),[all,setAll]=useState(false)
  useEffect(()=>{let stale=false;api<Catalog>('/conversions').then(d=>{if(!stale){setData(d);setError('')}}).catch(e=>{if(!stale)setError(e.message)});return()=>{stale=true}},[refresh])
  const open=data?.items.filter(i=>!i.converted)??[],done=data?.items.filter(i=>i.converted)??[]
  const tile=(i:Item)=><button key={i.id} className="position-tile" disabled={disabled} onClick={()=>onStart(i.id)} aria-label={`Converti il vantaggio della partita #${i.number}`}>
    <MiniBoard fen={i.fen} orientation={i.color}/><strong>Partita #{i.number} · mossa {i.moveNumber}</strong>
    <small>{i.evaluation} · Maia {i.elo} · {i.drawn?'finita patta':'persa'}</small>
    {i.last&&<small>{i.converted?'✓ convertito':i.last==='assisted'?'vinta con aiuto':'non ancora convertito'} · {i.tries} {i.tries===1?'prova':'prove'}</small>}</button>
  return <section className="panel drill-personal" aria-label="Converti il vantaggio">
    <div className="section-head"><div><span className="eyebrow">DALLE TUE PARTITE</span><h2>Converti il vantaggio</h2></div>{data&&<span className="count-chip">{data.converted}/{data.total}</span>}</div>
    <p className="muted">Partite contro Maia in cui avevi almeno 3 punti di vantaggio e che non hai vinto. Riparti dall’ultima posizione vincente, contro lo stesso livello, e porta a casa la vittoria.</p>
    {error&&<p role="alert">{error}</p>}{!data&&!error&&<p role="status">Caricamento…</p>}
    {data&&!data.total&&<p className="empty-text">Nessuna vittoria sfuggita fra le partite analizzate.</p>}
    {data&&data.total>0&&!open.length&&<p role="status"><strong>Hai convertito tutte le posizioni.</strong></p>}
    <div className="position-grid">{(all?open:open.slice(0,SHOWN)).map(tile)}</div>
    {open.length>SHOWN&&<button className="quiet" onClick={()=>setAll(!all)}>{all?'Mostra meno':`Mostra tutte (${open.length})`}</button>}
    {done.length>0&&<details><summary>Già convertite ({done.length})</summary><div className="position-grid">{done.map(tile)}</div></details>}
    <InfoNote summary="Quando conta come convertito">Conta la vittoria, per matto o perché Maia abbandona, senza suggerimenti e senza annullare mosse. Il livello di Maia è quello della partita di partenza e non c’è limite di mosse.</InfoNote>
  </section>
}
