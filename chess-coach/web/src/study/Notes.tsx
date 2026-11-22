import {useEffect,useState} from 'react'
import {api} from '../api'
import MiniBoard from '../MiniBoard'
import NoteForm,{type Note} from './NoteForm'

const dateText=(day:string)=>new Date(day+'T12:00:00').toLocaleDateString('it-IT',{day:'numeric',month:'long',year:'numeric'})

/** Taccuino: what the player decided to remember, in their own words, newest first. */
export default function Notes({onPuzzle}:{onPuzzle:(id:string)=>void}){
  const [notes,setNotes]=useState<Note[]|null>(null),[error,setError]=useState(''),[editing,setEditing]=useState<number|null>(null),[query,setQuery]=useState('')
  const load=()=>api<{notes:Note[]}>('/notes').then(d=>setNotes(d.notes)).catch(e=>setError((e as Error).message))
  useEffect(()=>{void load()},[])
  async function remove(note:Note){
    if(!window.confirm(`Eliminare la nota «${note.phrase}»?`))return
    try{await api(`/notes/${note.id}/delete`,{});await load()}catch(e){setError((e as Error).message)}
  }
  const words=query.trim().toLowerCase()
  const shown=notes?.filter(n=>!words||(n.phrase+' '+n.example+' '+(n.code??'')).toLowerCase().includes(words))
  return <div className="notes">
    <section className="panel study-toolbar"><div><span className="eyebrow">TACCUINO</span><h2>Che cosa ho imparato</h2><p className="muted">Una frase da ricordare e un esempio, con la data. La scrivi tu: dopo un puzzle anche da «Annota nel taccuino», con la posizione.</p></div></section>
    <section className="panel"><h3>Nuova nota</h3><NoteForm onSaved={()=>void load()}/></section>
    {error&&<div className="alert" role="alert">{error}</div>}
    {notes===null&&!error&&<p role="status">Caricamento del taccuino…</p>}
    {notes&&notes.length>0&&<section className="panel" aria-label="Note del taccuino">
      <label className="notes-search">Cerca <input type="search" value={query} onChange={e=>setQuery(e.target.value)}/></label>
      {shown?.length===0&&<p className="empty-text">Nessuna nota contiene «{query}».</p>}
      <ol className="notes-list">{shown?.map(n=><li key={n.id} className="note">
        {editing===n.id?<NoteForm noteId={n.id} initial={n} onSaved={()=>{setEditing(null);void load()}} onCancel={()=>setEditing(null)}/>:<>
          {n.fen&&<MiniBoard fen={n.fen} orientation={n.fen.split(' ')[1]==='b'?'b':'w'}/>}
          <div><time dateTime={n.day}>{dateText(n.day)}</time><p className="note-phrase">{n.phrase}</p>{n.example&&<p className="note-example">{n.example}</p>}
            <div className="row">{n.exerciseId&&<button className="quiet" onClick={()=>onPuzzle(n.exerciseId!)}>Apri il puzzle{n.code?` #${n.code}`:''}</button>}
              <button className="quiet" onClick={()=>setEditing(n.id)}>Modifica</button><button className="quiet" onClick={()=>void remove(n)}>Elimina</button></div></div></>}
      </li>)}</ol></section>}
    {notes?.length===0&&<section className="panel"><p className="empty-text">Il taccuino è vuoto: scrivi la prima nota qui sopra.</p></section>}
  </div>
}
