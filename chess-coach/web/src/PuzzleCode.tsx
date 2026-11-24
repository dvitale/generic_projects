import {useState} from 'react'
import {api} from './api'
import type {Exercise} from './types'

// Open any puzzle, due or not, from its short code: #46-16B. Blunder prevention passes its own path and label.
export default function PuzzleCode<T=Exercise>({disabled,onOpen,path='/exercises/code/',label='Codice del puzzle',form='Apri un puzzle dal codice',placeholder='#46-16B'}:
  {disabled:boolean;onOpen:(item:T)=>void;path?:string;label?:string;form?:string;placeholder?:string}){
  const [code,setCode]=useState('')
  const [error,setError]=useState('')
  async function open(e:React.FormEvent){
    e.preventDefault()
    if(!code.trim())return
    setError('')
    try{onOpen(await api<T>(path+encodeURIComponent(code.trim())));setCode('')}
    catch(err){setError(err instanceof Error?err.message:'Codice non trovato.')}
  }
  return <form className="puzzle-code-form" onSubmit={e=>void open(e)} aria-label={form}>
    <input aria-label={label} placeholder={placeholder} value={code} onChange={e=>setCode(e.target.value)} disabled={disabled}/>
    <button disabled={disabled||!code.trim()}>Apri</button>
    {error&&<small role="alert" className="error-text">{error}</small>}
  </form>
}
