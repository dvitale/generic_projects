import {useEffect,useRef,useState} from 'react'
import {api} from './api'
import FloatingPanel from './FloatingPanel'
import {LineReplay,type Explanation} from './MistakeExplanation'
import type {Game} from './types'

type Check={ply:number;blunder:boolean;loss:number;san:string;before?:string;after?:string;explanation?:Explanation}

const checks=new Map<string,Check>()

/** The player's last move: the latest ply at which the player was to move. */
function lastPlayerPly(game:Game){
  const first=game.initialFen.split(' ')[1],start=game.drill?.startPly??0
  for(let ply=game.moves.length-1;ply>=start;ply--)if((ply%2===0?first:first==='w'?'b':'w')===game.playerColor)return ply
  return null
}

/** «Perché è un blunder»: a red button after a move that loses at least 3 points, judged by the server on the same
 * two evaluations as the evaluation bar; the window explains why and plays the bad and the good line. */
export default function BlunderAlert({game}:{game:Game}){
  const ply=lastPlayerPly(game)
  const key=ply===null?'':`${game.id}:${game.initialFen}:${game.moves.slice(0,ply+1).join(' ')}`
  const [, setTick]=useState(0),[open,setOpen]=useState(false),toggle=useRef<HTMLButtonElement>(null)
  useEffect(()=>{
    setOpen(false)
    if(!key||checks.has(key))return
    let stopped=false
    // The same short delay as the bar: the server shares its evaluations, so the two requests search once.
    const timer=setTimeout(()=>{
      api<Check>(`/games/${game.id}/blunder?ply=${ply}`)
        .then(r=>{checks.set(key,r);if(!stopped)setTick(t=>t+1)})
        .catch(()=>{/* Without the engine no button appears. */})
    },150)
    return()=>{stopped=true;clearTimeout(timer)}
  },[key])
  const check=key?checks.get(key):undefined
  if(!check?.blunder||!check.explanation)return null
  // Looking is free; the server remembers it so that undoing this move makes the next try assisted.
  const see=()=>api(`/games/${game.id}/blunder/seen`,{ply:check.ply,revision:game.revision}).catch(()=>{/* The explanation still opens. */})
  const e=check.explanation,[number,turn]=[e.fen.split(' ')[5],e.fen.split(' ')[1]]
  const move=`${number}${turn==='w'?'.':'…'} ${check.san}`
  return <>
    <button ref={toggle} className="blunder-button" aria-expanded={open} onClick={()=>{if(!open)void see();setOpen(!open)}}><span aria-hidden="true">⚠</span> Perché è un blunder</button>
    {open&&<FloatingPanel anchor={toggle} title="Perché è un blunder" onClose={()=>setOpen(false)}>
      <div className="blunder-explanation">
        <p><strong>{move}</strong> · valutazione da <strong>{check.before}</strong> a <strong>{check.after}</strong> (perdi {(check.loss/100).toFixed(2).replace('.',',')})</p>
        <span className="insight-badge">{e.title}</span>
        <p className="mistake-explanation-text">{e.text}</p>
        {e.better&&<p className="muted">{e.better}</p>}
        <LineReplay key={key} explanation={e} explore/>
        <p className="footnote">Guardare la spiegazione non cambia nulla. Se però annulli la mossa, quella che giochi al suo posto sarà segnata come assistita (💡) ed esclusa dalle statistiche, come dopo «Suggerisci mossa».</p>
      </div>
    </FloatingPanel>}
  </>
}
