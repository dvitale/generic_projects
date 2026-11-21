import {useState} from 'react'
import {api} from './api'
import type {Exercise} from './types'

// Open any puzzle, due or not, from its short code: #46-16B.
export default function PuzzleCode({disabled,onOpen}:{disabled:boolean;onOpen:(ex:Exercise)=>void}){
  const [code,setCode]=useState('')
  const [error,setError]=useState('')
  async function open(e:React.FormEvent){
    e.preventDefault()
    if(!code.trim())return
    setError('')
    try{onOpen(await api<Exercise>('/exercises/code/'+encodeURIComponent(code.trim())));setCode('')}
    catch(err){setError(err instanceof Error?err.message:'Puzzle non trovato.')}
  }
  return <form className="puzzle-code-form" onSubmit={e=>void open(e)} aria-label="Apri un puzzle dal codice">
    <input aria-label="Codice del puzzle" placeholder="#46-16B" value={code} onChange={e=>setCode(e.target.value)} disabled={disabled}/>
    <button disabled={disabled||!code.trim()}>Apri</button>
    {error&&<small role="alert" className="error-text">{error}</small>}
  </form>
}
