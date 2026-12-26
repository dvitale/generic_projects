import {useEffect,useState} from 'react'
import {api} from './api'
import type {Game} from './types'

export type Quality={decisions:number;sound:number;errors:number;hardErrors?:number;inaccuracies:number;missedMates?:number;advantages:number;maintained:number}
type Kind='missed-mate'|'error'|'hard'|'inaccuracy'
type Timing={seconds?:number|null;quick?:boolean}
type Flagged=Timing&{ply:number;san:string;moveNumber:number;color:'w'|'b';kind:Kind;lossCp:number|null}
type Summary=Quality&{ready:boolean;quickSeconds?:number;givenBack?:{errors:number;returned:number}|null;moments:(Timing&{ply:number;san:string;loss:number;label?:string;hard?:boolean})[];flagged:Flagged[]}
// The active time of the move, when it was recorded: a lapse played at once was not looked at (backend/habits.py).
const took=(m:Timing)=>m.seconds==null?'':` · ${m.quick?'di getto, ':''}in ${m.seconds<60?`${Math.max(1,Math.round(m.seconds))} s`:`${Math.floor(m.seconds/60)} min ${Math.round(m.seconds%60)} s`}`
const kindLabel:Record<Kind,string>={'missed-mate':'Matto mancato',error:'Errore alla tua portata',hard:'Errore difficile',inaccuracy:'Imprecisione'}
export function QualityNumbers({data,onMistakes,expanded=false}:{data:Quality;onMistakes?:()=>void;expanded?:boolean}){
  const missed=data.missedMates??0,hard=data.hardErrors??0,near=data.errors-hard
  const severity=near||missed?'error':hard?'hard':data.inaccuracies?'inaccuracy':'none'
  const mistakes=<><strong className="quality-error-count">{near}</strong><span><span className="quality-error-count">{near===1?'errore':'errori'} alla tua portata</span>{missed>0&&<> · <span className="quality-error-count">{missed} {missed===1?'matto mancato':'matti mancati'}</span></>}{hard>0&&<> · <span className="quality-hard-count">{hard} {hard===1?'difficile':'difficili'}</span></>} · <span className="quality-inaccuracy-count">{data.inaccuracies} imprecisioni</span></span></>
  return <div className="quality-stats">
    <div><strong>{data.sound} / {data.decisions}</strong><span>decisioni senza perdite rilevanti</span></div>
    {onMistakes?<button className={`quality-mistakes severity-${severity}`} onClick={onMistakes} aria-expanded={expanded} aria-controls="quality-mistake-details">{mistakes}<small>{expanded?'Nascondi le mosse ↑':'Mostra le mosse ↓'}</small></button>:<div className={`quality-mistakes severity-${severity}`}>{mistakes}</div>}
    <div><strong>{data.advantages?`${data.maintained} / ${data.advantages}`:'—'}</strong><span>decisioni che conservano il vantaggio</span></div>
  </div>
}
export const qualityMethod='Solo le tue decisioni non obbligate; nei drill escludiamo la sequenza iniziale e ovunque le mosse giocate dopo un suggerimento. Le valutazioni oltre ±6,00 contano come ±6,00 (franchigia: la partita è già decisa, un margine più grande non cambia nulla). Imprecisione: perdita da 0,80 a meno di 1,80 punti; errore: almeno 1,80. È alla tua portata se il danno si vede subito: la risposta dà matto entro 3 mosse o ti fa perdere almeno 2 punti di materiale, anche con uno scacco e poi la presa dello stesso pezzo, oppure potevi guadagnarne almeno 2 con una presa o con una forchetta con scacco; altrimenti è difficile. Matto mancato: c’era un matto in 1 o 2 mosse e non l’hai giocato. Vantaggio conservato: almeno +1,50 prima e dopo la tua mossa, dalla tua prospettiva. Sono soglie operative, non punti Elo o pezzi necessariamente persi.'
export default function DecisionQuality({game,onPosition,onAnalyze,disabled}:{game:Game;onPosition:(ply:number)=>void;onAnalyze:()=>void;disabled:boolean}){
  const [data,setData]=useState<Summary|null>(null),[error,setError]=useState('')
  const [expanded,setExpanded]=useState(false)
  const [filter,setFilter]=useState<'all'|Kind>('all')
  useEffect(()=>{let stale=false;setData(null);setError('');setExpanded(false);setFilter('all');api<Summary>(`/games/${game.id}/decision-quality`).then(d=>{if(!stale)setData(d)}).catch(e=>{if(!stale)setError(e.message)});return()=>{stale=true}},[game.id,game.version,game.revision,game.analysis?.createdAt])
  const flagged=(data?.flagged??[]).filter(m=>filter==='all'||m.kind===filter)
  const quick=(data?.flagged??[]).filter(m=>m.quick&&(m.kind==='error'||m.kind==='missed-mate')).length,back=data?.givenBack
  return <section className="panel" aria-label="Qualità delle decisioni">
    <span className="eyebrow">LE TUE DECISIONI</span><h2>Qualità delle tue mosse</h2>
    {game.result&&<p><strong>{game.result==='1/2-1/2'?'Partita patta':game.result===(game.playerColor==='w'?'1-0':'0-1')?'Hai vinto':'Hai perso'} · {game.result}</strong></p>}
    {error?<p role="alert">{error}</p>:!data?<p role="status">Raccolta delle decisioni…</p>:!data.ready?<><p>Completa l’analisi Stockfish per vedere la qualità delle tue scelte.</p><button disabled={disabled} onClick={onAnalyze}>{disabled?'Analisi in corso…':'Analizza le decisioni'}</button></>:<>
      <QualityNumbers data={data} onMistakes={()=>setExpanded(v=>!v)} expanded={expanded}/>
      <section id="quality-mistake-details" aria-label="Mosse da rivedere" hidden={!expanded}>
        <div className="quality-filters" role="group" aria-label="Filtra le mosse">
          <button aria-pressed={filter==='all'} onClick={()=>setFilter('all')}>Tutte ({data.errors+data.inaccuracies+(data.missedMates??0)})</button>
          {!!data.missedMates&&<button className="severity-error" aria-pressed={filter==='missed-mate'} onClick={()=>setFilter('missed-mate')}>Matti mancati ({data.missedMates})</button>}
          <button className="severity-error" aria-pressed={filter==='error'} onClick={()=>setFilter('error')}>Alla tua portata ({data.errors-(data.hardErrors??0)})</button>
          {!!data.hardErrors&&<button className="severity-hard" aria-pressed={filter==='hard'} onClick={()=>setFilter('hard')}>Difficili ({data.hardErrors})</button>}
          <button className="severity-inaccuracy" aria-pressed={filter==='inaccuracy'} onClick={()=>setFilter('inaccuracy')}>Imprecisioni ({data.inaccuracies})</button>
        </div>
        {flagged.length?<><p className="footnote">Le tue mosse in ordine di partita. Selezionane una per aprire la posizione e il confronto con Stockfish e Maia.</p><ol className="quality-move-list">{flagged.map(m=><li key={m.ply}><button className={`moment quality-severity severity-${m.kind==='missed-mate'?'error':m.kind}`} data-ply={m.ply} onClick={()=>onPosition(m.ply)}><span>{m.moveNumber}{m.color==='w'?'.':'…'} {m.san} · {kindLabel[m.kind]}</span><small>{m.lossCp===null?'Confronto con matto':`Perdita ${(m.lossCp/100).toFixed(2)} punti`}{took(m)} · Rivedi →</small></button></li>)}</ol></>:<p>Nessuna mossa in questa categoria.</p>}
      </section>
      {!data.decisions?<p>Nessuna decisione non obbligata da valutare.</p>:!data.errors?<p>Nessun errore rilevante rilevato in queste {data.decisions} decisioni. È un risultato utile, anche se il profilo Maia fosse 600.</p>:data.errors===data.hardErrors&&!data.missedMates?<p>Nessun errore alla tua portata: quelli rimasti chiedono calcoli più lunghi o una valutazione della posizione.</p>:<p>Rivedi queste scelte e le risorse che avevi prima di giudicare l’intera partita.</p>}
      {!expanded&&data.moments.map(m=><button className={`moment quality-severity severity-${m.hard?'hard':m.label==='Matto mancato'||m.loss>=180?'error':'inaccuracy'}`} key={m.ply} data-ply={m.ply} onClick={()=>onPosition(m.ply)}><span>Rivedi {m.san} · {m.label==='Matto mancato'?'Matto mancato':m.hard?kindLabel.hard:m.loss>=180?kindLabel.error:'Imprecisione'}</span><small>{m.label==='Matto mancato'?'C’era un matto in 1–2 mosse':`Perdita ${(m.loss/100).toFixed(2)} punti`}{took(m)}</small></button>)}
      {quick>0&&<p className="habit-line">Di getto: <b>{quick}</b> fra errori alla tua portata e matti mancati {quick===1?'giocato':'giocati'} in meno di {data.quickSeconds} secondi.</p>}
      {back&&back.returned>0&&<p className="habit-line">{back.errors===1?'Al tuo errore alla portata':<>A <b>{back.returned} su {back.errors}</b> tuoi errori alla portata</>} l’avversario ha risposto con un errore suo: il risultato non {back.errors===1?'lo':'li'} mostra.</p>}
    </>}
    <details><summary>Come leggere questi dati</summary><p className="footnote">{qualityMethod} Analisi a budget limitato: le valutazioni possono cambiare approfondendo.</p><p className="footnote">“Senza perdite rilevanti” non dimostra che hai visto ed evitato una minaccia. Conservare il vantaggio misura singole scelte, non garantisce la vittoria finale.</p></details>
  </section>
}
