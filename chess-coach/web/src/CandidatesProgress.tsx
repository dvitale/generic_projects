import {useEffect,useState} from 'react'
import {api} from './api'

type Summary={sessions:number;chosen:number;listed:number;missing:number;forcingSolutions:number;forcingListed:number;window:number}

/** Progressi: how the candidates noted before a puzzle compared with the solution. */
export default function CandidatesProgress(){
  const [data,setData]=useState<Summary|null>(null)
  useEffect(()=>{api<Summary>('/candidates/summary').then(setData).catch(()=>setData(null))},[])
  if(!data?.sessions)return null
  const pct=(n:number)=>`${Math.round(n/data.sessions*100)}%`
  return <section className="panel candidates-progress" aria-label="Mosse candidate">
    <span className="eyebrow">MOSSE CANDIDATE</span><h3>La mossa giusta era fra le tue candidate?</h3>
    <p className="muted">Ultimi {data.sessions} puzzle con le candidate annotate (al massimo {data.window}).</p>
    <ul className="bar-list">
      <li><b>Trovata e scelta</b> {data.chosen} · {pct(data.chosen)}</li>
      <li><b>Trovata ma non scelta</b> {data.listed} · {pct(data.listed)} <small className="muted">la mossa c’era: è mancato il confronto delle risposte</small></li>
      <li><b>Assente dalle candidate</b> {data.missing} · {pct(data.missing)} <small className="muted">la ricerca ha lasciato fuori un tipo di mossa</small></li>
    </ul>
    {data.forcingSolutions>0&&<p>Nei {data.forcingSolutions} puzzle con una soluzione forzante, la lista conteneva uno scacco o una cattura {data.forcingListed} volte.</p>}
  </section>
}
