import {useEffect,useRef,useState,type ReactNode,type RefObject} from 'react'
import {createPortal} from 'react-dom'

interface Frame {x:number;y:number;w:number;h:number}
const KEY='chess-coach-floating-panel'
const clamp=(f:Frame):Frame=>{
  const w=Math.min(Math.max(f.w,300),innerWidth-16),h=Math.min(Math.max(f.h,220),innerHeight-16)
  return {w,h,x:Math.min(Math.max(f.x,8),innerWidth-w-8),y:Math.min(Math.max(f.y,8),innerHeight-h-8)}
}
function initial():Frame{
  try{const saved=JSON.parse(localStorage.getItem(KEY)??'null');if(saved)return clamp(saved)}catch{/* storage unavailable */}
  // Default: the right edge, where the coach column sits beside the board.
  const w=Math.min(460,innerWidth-16)
  return clamp({x:innerWidth-w-16,y:72,w,h:innerHeight-96})
}

/** The same column, but below or above the button that opened the window: that button also closes it. */
function clear(f:Frame,anchor?:HTMLElement|null):Frame{
  const r=anchor?.getBoundingClientRect()
  if(!r||r.right<=f.x||r.left>=f.x+f.w||r.bottom<=f.y||r.top>=f.y+f.h)return f
  const below=innerHeight-r.bottom-16,above=r.top-16
  if(Math.max(below,above)<220)return f
  const h=Math.min(f.h,Math.max(below,above))
  return {...f,h,y:below>=above?r.bottom+8:r.top-8-h}
}

/** Non-modal window fixed in the viewport: it stays beside the board while the page scrolls. */
export default function FloatingPanel({title,onClose,anchor,children}:{title:string;onClose:()=>void;anchor?:RefObject<HTMLElement|null>;children:ReactNode}){
  const [frame,setFrame]=useState(()=>clear(initial(),anchor?.current))
  const placed=useRef(frame)
  const panel=useRef<HTMLElement>(null)
  const drag=useRef<{dx:number;dy:number}|null>(null)
  // Only a window moved or resized by the user is remembered, not the place chosen for one button.
  useEffect(()=>{if(frame!==placed.current)try{localStorage.setItem(KEY,JSON.stringify(frame))}catch{/* storage unavailable */}},[frame])
  useEffect(()=>{
    const key=(e:KeyboardEvent)=>{if(e.key==='Escape')onClose()}
    const fit=()=>setFrame(f=>clamp(f))
    window.addEventListener('keydown',key);window.addEventListener('resize',fit)
    return()=>{window.removeEventListener('keydown',key);window.removeEventListener('resize',fit)}
  },[onClose])
  useEffect(()=>{
    // CSS resize changes the element size; keep the saved frame in step with it.
    const node=panel.current
    if(!node)return
    const observer=new ResizeObserver(()=>{if(!drag.current)setFrame(f=>f.w===node.offsetWidth&&f.h===node.offsetHeight?f:{...f,w:node.offsetWidth,h:node.offsetHeight})})
    observer.observe(node)
    return()=>observer.disconnect()
  },[])
  return createPortal(<section ref={panel} className="floating-panel" role="dialog" aria-modal="false" aria-label={title} style={{left:frame.x,top:frame.y,width:frame.w,height:frame.h}}>
    <header className="floating-head"
      onPointerDown={e=>{if((e.target as HTMLElement).closest('button'))return;drag.current={dx:e.clientX-frame.x,dy:e.clientY-frame.y};e.currentTarget.setPointerCapture(e.pointerId)}}
      onPointerMove={e=>{const d=drag.current;if(d)setFrame(f=>clamp({...f,x:e.clientX-d.dx,y:e.clientY-d.dy}))}}
      onPointerUp={()=>{drag.current=null}}>
      <strong>{title}</strong><span className="floating-hint" aria-hidden="true">⠿ trascina</span>
      <button aria-label="Chiudi spiegazione" onClick={onClose}>✕</button>
    </header>
    <div className="floating-body">{children}</div>
  </section>,document.body)
}
