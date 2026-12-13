import {useEffect,useState} from 'react'
import {api} from './api'
import {ShowLine} from './MistakeExplanation'

interface Group {key:string;kind:string;moves:string[];what:string;lever:string|null;pin:string|null;line:string[]}
interface Reading {text:string;early?:string[];late?:string[];line?:string[];move?:string}
interface Stubborn {active:boolean;waiting?:boolean;closed?:boolean;fen?:string;wrong?:number;summary?:string|null;groups?:Group[];order?:Reading[];threat?:Reading|null}

// A puzzle failed again and again: what the wrong moves share while it is open, the rest once it is closed.
export default function StubbornPuzzle({exerciseId,sessionId,version,closed}:{exerciseId:string;sessionId?:string;version:number;closed:boolean}){
  const [data,setData]=useState<Stubborn|null>(null)
  useEffect(()=>{
    let live=true
    setData(null)
    if(sessionId&&(version>0||closed))api<Stubborn>(`/exercises/${encodeURIComponent(exerciseId)}/stubborn?session_id=${encodeURIComponent(sessionId)}`).then(d=>{if(live)setData(d)}).catch(()=>{})
    return ()=>{live=false}
  },[exerciseId,sessionId,version,closed])
  if(!data?.active||data.waiting||!data.groups?.length||!data.fen)return null
  const fen=data.fen
  return <section className="panel stubborn-panel" aria-label="Perché questo puzzle ti blocca">
    <span className="eyebrow">PUZZLE OSTINATO</span><h3>Perché questo puzzle ti blocca</h3>
    {data.summary&&<p>{data.summary}</p>}
    <ul className="stubborn-groups">{data.groups.map(g=><li key={g.key}><strong>{g.moves.join(', ')}</strong> {g.what}{g.lever&&g.kind!=='reply'?` (${g.lever})`:''}. <ShowLine fen={fen} line={g.line} title={`${g.moves[0]}: ${g.what}`}/>{g.pin&&<small>{g.pin}</small>}</li>)}</ul>
    {data.closed?<>
      {data.order?.map(o=><p key={o.move} className="stubborn-reading"><b>Idea giusta, ordine sbagliato.</b> {o.text} {o.late&&<ShowLine fen={fen} line={o.late} title={`${o.move} dopo la mossa giusta`}/>}</p>)}
      {data.threat&&<p className="stubborn-reading"><b>La soluzione minaccia.</b> {data.threat.text} {data.threat.line&&data.threat.line.length>1&&<ShowLine fen={fen} line={data.threat.line} title="La minaccia della soluzione"/>}</p>}
      <small className="footnote">Questo puzzle torna dopo 1, 3 e 7 giorni.</small>
    </>:<small className="footnote">{data.groups[0].kind==='slow'?'Le mosse più provate vincono comunque, ma qui c’è un matto più rapido. Cercalo fra scacchi e catture.':data.groups[0].kind==='won'?'Le mosse più provate vincono comunque, ma qui c’è un matto. Cercalo fra scacchi e catture.':'Cerca una mossa che renda innocua la risposta più frequente.'} A puzzle chiuso qui trovi anche perché la soluzione funziona.</small>}
  </section>
}
