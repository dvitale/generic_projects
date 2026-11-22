import {useEffect,useState} from 'react'
import {Chess} from 'chess.js'
import {api} from './api'
import type {Attempt,Exercise,PuzzleSession} from './types'

export type Intent='attack'|'defend'|'trade'|'improve'
export const intents:[Intent,string][]=[['attack','Attacca o minaccia'],['defend','Difende'],['trade','Cattura o cambia'],['improve','Migliora un pezzo']]
const intentLabel=(i:Intent)=>intents.find(x=>x[0]===i)?.[1].toLowerCase()??i
type Candidate={move:string;san:string;intent:Intent|null}
type Judged={move:string;san:string;intent:Intent;ok:boolean;reply:string[]}
type View={saved:boolean;moves?:(Judged|Candidate)[];outcome?:'chosen'|'listed'|'missing';text?:string;notes?:string[];solution?:string}
const MAX=3
const STORAGE='sparringmate.puzzleCandidates'
const outcomeTitles={chosen:'✓ La mossa giusta era fra le candidate e l’hai scelta',listed:'La mossa giusta era fra le candidate',missing:'La mossa giusta non era fra le candidate'}

/** Candidate moves before the first try of a puzzle: while collecting, board moves are noted, not played. */
export function usePuzzleCandidates(exercise:Exercise|null,session:PuzzleSession|null,attempt:Attempt|null,hints:number){
  const [enabled,setEnabled]=useState(()=>localStorage.getItem(STORAGE)!=='off')
  const [list,setList]=useState<Candidate[]>([]),[view,setView]=useState<View|null>(null),[skipped,setSkipped]=useState(false)
  const [error,setError]=useState(''),[busy,setBusy]=useState(false)
  const key=(exercise?.id??'')+':'+(session?.id??'')
  useEffect(()=>{
    setList([]);setView(null);setSkipped(false);setError('')
    if(!exercise||!session)return
    let stale=false
    api<View>(`/exercises/${exercise.id}/candidates?session_id=${session.id}`).then(v=>{if(!stale)setView(v)}).catch(()=>{if(!stale)setView({saved:false})})
    return()=>{stale=true}
  },[key])
  // Once the puzzle is closed the reading arrives: which candidate worked, and what the list left out.
  useEffect(()=>{
    if(!exercise||!session||!attempt?.closed||!view?.saved||view.outcome)return
    let stale=false
    api<View>(`/exercises/${exercise.id}/candidates?session_id=${session.id}`).then(v=>{if(!stale)setView(v)}).catch(e=>{if(!stale)setError((e as Error).message)})
    return()=>{stale=true}
  },[key,attempt?.closed,view?.saved,view?.outcome])
  const collecting=enabled&&!!exercise&&!!session&&view!==null&&!view.saved&&!skipped&&session.version===0&&!attempt&&hints===0
  function add(move:string){
    if(!exercise||list.some(c=>c.move===move))return
    if(list.length>=MAX){setError(`Al massimo ${MAX} candidate: togline una per aggiungerne un’altra.`);return}
    let san=move
    try{san=new Chess(exercise.fen).move({from:move.slice(0,2),to:move.slice(2,4),promotion:move[4]}).san}catch{return}
    setError('');setList(l=>[...l,{move,san,intent:null}])
  }
  async function save(){
    if(!exercise||!session)return
    setBusy(true);setError('')
    try{const saved=await api<View>(`/exercises/${exercise.id}/candidates`,{session_id:session.id,moves:list.map(c=>({move:c.move,intent:c.intent}))});setView({...saved,saved:true})}
    catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  function toggle(on:boolean){localStorage.setItem(STORAGE,on?'on':'off');setEnabled(on)}
  const arrows=collecting?list.map(c=>c.move):view?.saved&&!attempt?.closed?(view.moves??[]).map(c=>c.move):[]
  return {collecting,add,arrows,panel:{collecting,enabled,toggle,list,setList,save,skip:()=>setSkipped(true),view,error,busy,closed:!!attempt?.closed,started:!!session&&!!exercise}}
}

export default function PuzzleCandidates({collecting,enabled,toggle,list,setList,save,skip,view,error,busy,closed,started}:ReturnType<typeof usePuzzleCandidates>['panel']){
  if(!started)return null
  const setIntent=(move:string,intent:Intent)=>setList(l=>l.map(c=>c.move===move?{...c,intent}:c))
  if(collecting)return <section className="puzzle-candidates collecting" aria-label="Mosse candidate">
    <h3>Prima di muovere: le tue candidate</h3>
    <p className="muted">Muovi sulla scacchiera da una a tre mosse che vorresti confrontare: non vengono giocate. Per ognuna scegli che cosa deve fare. Poi gioca la tua scelta.</p>
    {!!list.length&&<ol className="candidate-list">{list.map(c=><li key={c.move}><b>{c.san}</b>
      <span className="chip-row" role="group" aria-label={`Che cosa fa ${c.san}`}>{intents.map(([id,label])=><button key={id} type="button" className="chip" aria-pressed={c.intent===id} onClick={()=>setIntent(c.move,id)}>{label}</button>)}</span>
      <button type="button" className="quiet" aria-label={`Togli ${c.san}`} onClick={()=>setList(l=>l.filter(x=>x.move!==c.move))}>×</button></li>)}</ol>}
    {error&&<p className="error-text" role="alert">{error}</p>}
    <div className="row"><button className="primary" disabled={busy||!list.length||list.some(c=>!c.intent)} title={list.some(c=>!c.intent)?'Scegli che cosa fa ogni candidata':undefined} onClick={()=>void save()}>Ho le mie candidate: ora gioco</button>
      <button type="button" className="quiet" onClick={skip}>Salta per questo puzzle</button></div>
    <label className="candidate-toggle"><input type="checkbox" checked={enabled} onChange={e=>toggle(e.target.checked)}/> Chiedimi le candidate prima di ogni puzzle</label>
  </section>
  if(view?.saved&&view.outcome)return <section className={`puzzle-candidates reading ${view.outcome}`} aria-label="Le tue candidate">
    <h3>{outcomeTitles[view.outcome]}</h3>
    <ul className="candidate-list">{(view.moves as Judged[]).map(c=><li key={c.move}><b>{c.san}</b> <small className="muted">{intentLabel(c.intent)}</small> {c.ok?<span className="success-text">funziona</span>:<span className="error-text">non funziona{c.reply.length?<>: {c.san} {c.reply.join(' ')}</>:''}</span>}</li>)}</ul>
    <p>{view.text}</p>{view.notes?.map(n=><p key={n} className="muted">{n}</p>)}
  </section>
  if(view?.saved&&!closed)return <section className="puzzle-candidates" aria-label="Le tue candidate">
    <p><b>Le tue candidate:</b> {(view.moves??[]).map(c=>`${c.san} (${intentLabel((c as Candidate).intent as Intent)})`).join(', ')}. Per ognuna cerca la risposta più forte dell’avversario, poi gioca la tua scelta.</p>
  </section>
  if(!enabled&&!closed&&!view?.saved)return <label className="candidate-toggle"><input type="checkbox" checked={false} onChange={e=>toggle(e.target.checked)}/> Chiedimi le candidate prima di ogni puzzle</label>
  return null
}
