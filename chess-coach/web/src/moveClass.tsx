import type {Decision} from './types'

export type MoveClass='best'|'good'|'inaccuracy'|'hard'|'error'|'blunder'|'missedMate'|'forced'
/** What a move shows: its class, or the book for a theory move Stockfish has nothing against. */
export type MoveMark=MoveClass|'book'

/** A move in the opening catalogue shows the book instead of ★ or ✓; a theory move Stockfish flags keeps its flag. */
export function markMove(kind:MoveClass,inBook:boolean):MoveMark{
  return inBook&&(kind==='best'||kind==='good')?'book':kind
}

/** Backend thresholds for inaccuracies and errors (80 and 180 centipawns); 300 or more is a blunder. The loss is on the
 * capped outcome scale (review_loss: beyond ±600 the game is decided); a mate in 1–2 not played is its own class,
 * and so is an error out of the player's reach (backend/reach.py), whatever its loss. */
export function classifyMove(d:Pick<Decision,'loss'|'played'|'best'|'forced'|'missedMate'|'hard'>):MoveClass{
  if(d.forced)return 'forced'
  if(d.missedMate)return 'missedMate'
  if(d.hard)return 'hard'
  if(d.loss>=300)return 'blunder'
  if(d.loss>=180)return 'error'
  if(d.loss>=80)return 'inaccuracy'
  return d.best.pv[0]===d.played?'best':'good'
}

export const moveClassInfo:Record<MoveMark,{symbol:string;label:string}>={
  book:{symbol:'',label:'Mossa di teoria'},
  best:{symbol:'★',label:'Scelta di Stockfish'},
  good:{symbol:'✓',label:'Buona scelta'},
  inaccuracy:{symbol:'?!',label:'Imprecisione'},
  hard:{symbol:'?',label:'Errore difficile'},
  error:{symbol:'?',label:'Errore rilevante'},
  blunder:{symbol:'??',label:'Errore grave'},
  missedMate:{symbol:'#?',label:'Matto mancato'},
  forced:{symbol:'□',label:'Mossa obbligata'},
}

/** The symbol of a mark: text, or a small open book drawn in the text colour. */
export function MoveSymbol({kind}:{kind:MoveMark}){
  return kind==='book'?<svg className="book-icon" viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" d="M1.5 3.2C3.4 2.3 5.8 2.4 7.4 3.6v9.6c-1.6-1.1-4-1.2-5.9-.4zM14.5 3.2c-1.9-.9-4.3-.8-5.9.4v9.6c1.6-1.1 4-1.2 5.9-.4z"/></svg>:<>{moveClassInfo[kind].symbol}</>
}

export function MoveClassIcon({kind}:{kind:MoveMark}){
  return <span className={`move-class move-class-${kind}`} title={moveClassInfo[kind].label}><MoveSymbol kind={kind}/></span>
}
