import {useState} from 'react'
import {api} from '../api'

export interface Note {id:number;day:string;phrase:string;example:string;fen:string|null;exerciseId:string|null;code:string|null;createdAt:string;updatedAt:string}
type Draft={day?:string;phrase?:string;example?:string;fen?:string|null;exerciseId?:string|null}
const today=()=>{const d=new Date();return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`}

/** One Taccuino note: date, the sentence to remember and a descriptive example; a puzzle position when it comes from one. */
export default function NoteForm({initial={},noteId,onSaved,onCancel}:{initial?:Draft;noteId?:number;onSaved:(note:Note)=>void;onCancel?:()=>void}){
  const [day,setDay]=useState(initial.day??today()),[phrase,setPhrase]=useState(initial.phrase??''),[example,setExample]=useState(initial.example??'')
  const [error,setError]=useState(''),[busy,setBusy]=useState(false)
  async function save(){
    setBusy(true);setError('')
    try{
      const note=await api<Note>(noteId?`/notes/${noteId}`:'/notes',{day,phrase,example,fen:initial.fen??null,exerciseId:initial.exerciseId??null})
      if(!noteId){setPhrase('');setExample(initial.example??'');setDay(today())}
      onSaved(note)
    }catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  return <form className="note-form" aria-label={noteId?'Modifica la nota':'Nuova nota'} onSubmit={e=>{e.preventDefault();void save()}}>
    <label>Data <input type="date" required value={day} onChange={e=>setDay(e.target.value)}/></label>
    <label>Frase da ricordare <input required minLength={3} maxLength={300} value={phrase} placeholder="Prima di difendere, controlla se chi difende è inchiodato" onChange={e=>setPhrase(e.target.value)}/></label>
    <label>Esempio <textarea rows={4} maxLength={2000} value={example} placeholder="La posizione, la mossa che avevi pensato e perché non funzionava" onChange={e=>setExample(e.target.value)}/></label>
    {error&&<p className="error-text" role="alert">{error}</p>}
    <div className="row"><button className="primary" type="submit" disabled={busy||phrase.trim().length<3}>{noteId?'Salva le modifiche':'Salva nel taccuino'}</button>{onCancel&&<button type="button" className="quiet" onClick={onCancel}>Annulla</button>}</div>
  </form>
}
