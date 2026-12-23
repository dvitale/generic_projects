import {useEffect,useState} from 'react'
import {api} from './api'
import type {TrainingItem} from './TrainingPlan'

type Step={id:'reviews';done:number;target:number;complete:boolean;next:TrainingItem|null}
  |{id:'serious';state:'todo'|'running'|'analyzing'|'cause'|'done';done:number;target:number;complete:boolean}
  |{id:'safety'|'pressure'|'convert';done:number;target:number;complete:boolean}
export type TodayStep=Step
const serious={todo:'da giocare',running:'in corso',analyzing:'attende l’analisi',cause:'manca il motivo dell’errore',done:'fatta'}

function text(s:Step):[string,string]{
  if(s.id==='reviews')return ['Ripassi',s.complete&&s.done<s.target?'niente in coda':`${s.done} di ${s.target}`]
  if(s.id==='serious')return ['Partita seria',serious[s.state]]
  return s.id==='convert'?['Converti il vantaggio',s.complete?'fatto':'una posizione']:[s.id==='safety'?'È sicura?':'Cosa è cambiato?',`${s.done} di ${s.target}`]
}

/** The three steps of the day, on top of Play and of the training page. `refresh` changes when a step may have moved. */
export default function Today({onStep,refresh,disabled}:{onStep:(step:Step)=>void;refresh?:string;disabled?:boolean}){
  const [data,setData]=useState<{activeDay:boolean;steps:Step[]}|null>(null)
  useEffect(()=>{let stale=false;api<{activeDay:boolean;steps:Step[]}>('/today').then(d=>{if(!stale)setData(d)}).catch(()=>{/* The day is a guide: the page works without it. */});return()=>{stale=true}},[refresh])
  if(!data)return null
  const next=data.steps.find(s=>!s.complete)?.id
  return <section className="today" aria-label="Oggi"><strong>{data.steps.every(s=>s.complete)?'Oggi: fatto ✓':data.activeDay?'Oggi':'Oggi: pausa'}</strong>
    <ol>{data.steps.map(s=>{const [name,state]=text(s);return <li key={s.id}><button className={s.complete?'today-done':s.id===next?'today-next':''} aria-current={s.id===next?'step':undefined} disabled={disabled} onClick={()=>onStep(s)}><span aria-hidden="true">{s.complete?'✓':'○'}</span><span>{name}<small>{state}</small></span></button></li>})}</ol>
  </section>
}
