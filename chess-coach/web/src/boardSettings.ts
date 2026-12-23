import {useSyncExternalStore} from 'react'

export type BoardTheme='green'|'brown'|'blue'
export type Look='light'|'soft'
export type BoardSettings={look:Look;theme:BoardTheme;sound:boolean;evalBar:boolean}
export const boardThemes:{id:BoardTheme;label:string}[]=[{id:'green',label:'Verde'},{id:'brown',label:'Legno'},{id:'blue',label:'Blu'}]
/** The whole interface: «soft» lowers the whites of panels, page and board (style.css, data-look). */
export const looks:{id:Look;label:string}[]=[{id:'light',label:'Chiaro'},{id:'soft',label:'Riposante'}]

const storageKey='sparringmate-board'
const defaults:BoardSettings={look:'light',theme:'green',sound:true,evalBar:true}
const listeners=new Set<()=>void>()
let current=read()
applyLook()

function applyLook(){if(typeof document!=='undefined')document.documentElement.dataset.look=current.look}

function read():BoardSettings{
  try{
    const saved=JSON.parse(localStorage.getItem(storageKey)||'{}')
    return {look:looks.some(l=>l.id===saved.look)?saved.look:defaults.look,theme:boardThemes.some(t=>t.id===saved.theme)?saved.theme:defaults.theme,sound:typeof saved.sound==='boolean'?saved.sound:defaults.sound,
      evalBar:typeof saved.evalBar==='boolean'?saved.evalBar:defaults.evalBar}
  }catch{return defaults}
}

export function updateBoardSettings(change:Partial<BoardSettings>){
  current={...current,...change}
  applyLook()
  try{localStorage.setItem(storageKey,JSON.stringify(current))}catch{/* Preferences stay in memory. */}
  listeners.forEach(listener=>listener())
}

export function boardSettings(){return current}

export function useBoardSettings(){
  return useSyncExternalStore(listener=>{listeners.add(listener);return()=>listeners.delete(listener)},()=>current)
}
