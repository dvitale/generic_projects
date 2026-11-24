import {useEffect,useRef,useState} from 'react'
import Board,{type AnalysisArrow} from './Board'
import {api} from './api'
import {objectiveScore} from './evalText'
import ScoreNote from './ScoreNote'
import {useBoardOrientation} from './boardFlip'
import type {Color} from './types'

type Verdict='game'|'good'|'partial'|'weak'|'other'|'shown'
interface Score {cp:number;mate:number|null}
interface Judged extends Score {san:string;loss:number;label:string;best:string;bestScore:Score;live?:boolean}
export interface Run {firstPly:number;fromNumber:number;id:string;startedAt:string;finishedAt:string|null;nextPly:number;answered:number;found:number;clean:number;shown:number;total:number}
export interface WalkItem {id:string;title:string;game:number;side:Color;event:string;opening:string;result:string|null;summary:string;total:number;current:Run|null;last:Run|null;best:Run|null;completed?:boolean}
interface Reply {ply:number;san:string;uci:string;number:number;white:boolean;note:string;page:number;engine:Judged}
interface GameMove extends Reply {guessed:boolean;fen:string;lesson:string|null;explanation:string;bookIdea:string|null;engineNote:string|null}
interface WalkGame {moves:GameMove[];result:string|null;ending:string|null}
interface Step {walk:string;ply:number;number:number;total:number;fen:string;turn:Color;line:string;lastMove:string|null;replies:Reply[];question:string;hints:string[];lesson:string|null;legalMoves:string[];run:Run}
interface Considered extends Score {san:string;uci:string;verdict:Verdict;note:string}
interface Answer {success:boolean;verdict:Verdict;verdictLabel:string;move:string;uci:string;shown:boolean;note:string|null;counted:boolean;hints:number;played:string;playedUci:string;explanation:string;bookIdea:string|null;engineNote:string|null;page:number;lesson:string|null;
  engine:{depth:number;lines:(Score&{san:string;pv:string[]})[];move:Judged;played:Judged};moves:Considered[];nextPly:number|null;finished:boolean;tail:Reply[];result:string|null;ending:string|null;citation:string;run:Run;fenAfter:string;lastMove:string}

const START='rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'
const VERDICT:Record<Verdict,string>={game:'Partita',good:'Valida',partial:'Sensata',weak:'Debole',other:'Fuori lista',shown:'Mostrata'}
const moveName=(r:Reply)=>`${r.number}${r.white?'.':'…'}${r.san}`
const judgement=(j:Judged,turn:Color)=>j.best===j.san?`la prima scelta del motore (${objectiveScore(j,turn)})`:`${j.label}, ${objectiveScore(j,turn)} · migliore ${j.best} ${objectiveScore(j.bestScore,turn)}`
const sideName=(c:Color)=>c==='w'?'il Bianco':'il Nero'
const citation=(walk:WalkItem)=>`Partita ${walk.game} del libro: ${walk.title}, ${walk.event}.`

function useWalkGame(id:string){
  const [game,setGame]=useState<WalkGame|null>(null)
  useEffect(()=>{void api<WalkGame>(`/lesson-walks/${id}/moves`).then(setGame).catch(()=>setGame(null))},[id])
  return game
}

/** ← and → move through the positions when the focus is not in a field, as in Review. */
function useArrowKeys(step:(delta:number)=>void){
  useEffect(()=>{
    const key=(event:KeyboardEvent)=>{
      const target=event.target as HTMLElement|null
      if(event.defaultPrevented||event.altKey||event.ctrlKey||event.metaKey||target?.closest('input,textarea,select'))return
      const delta=event.key==='ArrowLeft'?-1:event.key==='ArrowRight'?1:0
      if(delta){event.preventDefault();step(delta)}
    }
    window.addEventListener('keydown',key)
    return ()=>window.removeEventListener('keydown',key)
  },[step])
}

/** Navigation bar and move list under the board: `ply` positions are shown out of the `upto` reachable ones. */
function WalkNav({moves,ply,upto,onPosition}:{moves:GameMove[];ply:number;upto:number;onPosition:(ply:number)=>void}){
  const rows:{number:number;w?:GameMove;b?:GameMove}[]=[]
  for(const move of moves.slice(0,upto)){
    if(rows.at(-1)?.number!==move.number)rows.push({number:move.number})
    rows[rows.length-1][move.white?'w':'b']=move
  }
  const shown=moves[ply-1],list=useRef<HTMLDivElement>(null)
  // Keep the move shown in sight inside the list, without scrolling the page.
  useEffect(()=>{
    const box=list.current,active=box?.querySelector<HTMLElement>('[aria-current="step"]')
    if(!box||!active)return
    const item=active.getBoundingClientRect(),frame=box.getBoundingClientRect()
    if(item.top<frame.top)box.scrollTop+=item.top-frame.top
    else if(item.bottom>frame.bottom)box.scrollTop+=item.bottom-frame.bottom
  },[ply,upto])
  return <>
    <div className="board-toolbar review-controls" aria-label="Navigazione della partita">
      <button aria-label="Posizione iniziale" disabled={ply===0} onClick={()=>onPosition(0)}>⏮</button>
      <button aria-label="Mossa precedente" disabled={ply===0} onClick={()=>onPosition(ply-1)}>◀</button>
      <span className="review-step">{shown?moveName(shown):'Inizio'}<small>{ply} / {upto}</small></span>
      <button aria-label="Mossa successiva" disabled={ply>=upto} onClick={()=>onPosition(ply+1)}>▶</button>
      <button aria-label="Ultima posizione" disabled={ply>=upto} onClick={()=>onPosition(upto)}>⏭</button>
    </div>
    {rows.length>0&&<div className="walk-moves" ref={list} aria-label="Mosse della partita">{rows.map(row=><div className="move-history-row" key={row.number}><span>{row.number}.</span>
      {(['w','b'] as const).map(color=>{const move=row[color]
        return move?<button key={color} aria-current={ply===move.ply+1?'step':undefined} className={move.guessed?'walk-guessed':undefined} onClick={()=>onPosition(move.ply+1)}>{move.san}</button>:<span key={color}>{color==='w'?'…':''}</span>})}
    </div>)}</div>}
  </>
}

/** What the book and Stockfish say about one move of the game. */
function MovePanel({walk,move}:{walk:WalkItem;move:GameMove}){
  const turn:Color=move.white?'w':'b'
  return <section className="panel walk-move" aria-label="Mossa mostrata">
    <span className="eyebrow">{move.guessed?`MOSSA DA INDOVINARE · ${sideName(walk.side).toUpperCase()}`:'RISPOSTA DELL’AVVERSARIO'} · P. {move.page}</span>
    <h3>{moveName(move)}</h3>
    <p>{move.explanation}</p>
    {move.bookIdea&&<p className="footnote">{move.bookIdea}</p>}
    <p className="footnote">Stockfish: {judgement(move.engine,turn)}.</p>
    {move.engineNote&&<p className="lesson-disagree">{move.engineNote}</p>}
  </section>
}

/** Leggi la partita: the whole book game, move by move, with no guessing and no score. */
export function WalkReader({walk,onExit,onGuess,onPlayFrom}:{walk:WalkItem;onExit:()=>void;onGuess:(ply:number)=>void;onPlayFrom?:(fen:string,color:Color,title:string)=>void}){
  const game=useWalkGame(walk.id),[ply,setPly]=useState(0)
  const orientation=useBoardOrientation(walk.side)
  const total=game?.moves.length??0
  const go=(target:number)=>setPly(Math.max(0,Math.min(total,target)))
  useArrowKeys(delta=>go(ply+delta))
  const move=game?.moves[ply-1],fen=move?.fen??START,turn:Color=fen.split(' ')[1]==='b'?'b':'w'
  const nextGuess=game?.moves.find(m=>m.guessed&&m.ply>=ply)
  return <div className="training-layout layout-prevention lessons lesson-walk">
    <section className="board-column">
      <div className="player-row"><div className="player-info"><strong>{walk.title}</strong><small>{walk.event} · {walk.opening} · dalla parte del{walk.side==='w'?' Bianco':' Nero'}</small></div></div>
      <Board fen={fen} orientation={orientation} interactive={false} legalMoves={[]} onMove={()=>undefined} lastMove={move?.uci}/>
      {game&&<WalkNav moves={game.moves} ply={ply} upto={total} onPosition={go}/>}
    </section>
    <aside className="coach-column">
      <section className="panel lesson-question" aria-label="Leggi la partita">
        <span className="eyebrow">LEGGI LA PARTITA {walk.game} · {ply} DI {total}</span>
        {ply===0&&<p>{walk.summary}</p>}
        {ply===0&&<p className="footnote">Scorri le mosse con ◀ ▶ sotto la scacchiera o con i tasti ← →: per ogni mossa leggi l’idea del libro e il giudizio di Stockfish.</p>}
        <div className="lesson-actions">
          {nextGuess&&<button className="primary" onClick={()=>onGuess(nextGuess.ply)} title="Da qui indovini le mosse, con il punteggio">Indovina da qui →</button>}
          <button onClick={onExit}>Tutte le lezioni</button>
          {onPlayFrom&&ply<total&&<button className="play-from" title="Nuova partita contro Maia da questa posizione" onClick={()=>onPlayFrom(fen,turn,`Segui la partita ${walk.game} di Chernev, mossa ${fen.split(' ')[5]}${turn==='w'?'.':'…'}`)}>Gioca da qui col {turn==='w'?'Bianco':'Nero'}</button>}
        </div>
      </section>
      {move&&<MovePanel walk={walk} move={move}/>}
      {game&&ply===total&&<section className="panel walk-end" aria-label="Fine della partita"><span className="eyebrow">FINE · {game.result}</span>{game.ending&&<p>{game.ending}</p>}</section>}
      <p className="footnote lesson-citation">{citation(walk)}</p>
    </aside>
  </div>
}

/** Segui la partita: the player guesses every move of one side of a book game; the other side's moves are played for them.
 * The bar under the board browses the positions already reached, without giving away the moves to come. */
export default function LessonWalk({walk,start,onExit,onPlayFrom}:{walk:WalkItem;start:Step;onExit:()=>void;onPlayFrom?:(fen:string,color:Color,title:string)=>void}){
  const [current,setCurrent]=useState<Step>(start),[answer,setAnswer]=useState<Answer|null>(null),[shown,setShown]=useState(0)
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[view,setView]=useState<number|null>(null)
  const game=useWalkGame(walk.id)
  const orientation=useBoardOrientation(walk.side)
  const side=sideName(walk.side)
  async function call<T>(work:()=>Promise<T>,then:(v:T)=>void){
    setBusy(true);setError('')
    try{then(await work());setView(null)}catch(e){setError((e as Error).message)}finally{setBusy(false)}
  }
  const play=(uci:string)=>{if(!answer)void call(()=>api<Answer>(`/lesson-walks/${walk.id}/answer`,{run:current.run.id,ply:current.ply,move:uci,hints:shown}),setAnswer)}
  const show=()=>void call(()=>api<Answer>(`/lesson-walks/${walk.id}/answer`,{run:current.run.id,ply:current.ply,show:true,hints:shown}),setAnswer)
  const go=(ply:number)=>void call(()=>api<Step>(`/lesson-walks/${walk.id}/runs/${current.run.id}?ply=${ply}`),s=>{setCurrent(s);setAnswer(null);setShown(0)})
  const restart=()=>void call(()=>api<Step>(`/lesson-walks/${walk.id}/start`,{}),s=>{setCurrent(s);setAnswer(null);setShown(0)})
  const run=answer?.run??current.run
  const finished=answer?.finished
  // The positions reached so far: up to the move to guess, or up to the game move once answered.
  const reach=answer?(finished?game?.moves.length??current.ply+1:current.ply+1):current.ply
  const position=(target:number)=>setView(target>=reach?null:Math.max(0,target))
  useArrowKeys(delta=>position((view??reach)+delta))
  const browsing=view!==null&&game!==null
  const viewed=browsing?game.moves[view-1]:undefined
  const arrows:AnalysisArrow[]=answer?[...(answer.move!==answer.played?[{move:answer.uci,source:'played' as const,rank:0}]:[]),{move:answer.playedUci,source:'solution',rank:0},
    ...(answer.engine.lines[0]?.pv[0]?[{move:answer.engine.lines[0].pv[0],source:'stockfish' as const,rank:0}]:[])]:[]
  return <div className="training-layout layout-prevention lessons lesson-walk">
    <section className="board-column">
      <div className="player-row"><div className="player-info"><strong>{walk.title}</strong><small>{walk.event} · {walk.opening} · giochi con {side}</small></div>
        <span className="walk-score" aria-label="Punteggio">{run.found} su {run.answered} trovate{run.shown?` · ${run.shown} mostrate`:''}</span></div>
      {browsing?<Board fen={viewed?.fen??START} orientation={orientation} interactive={false} legalMoves={[]} onMove={()=>undefined} lastMove={viewed?.uci}/>
        :<Board fen={answer?.fenAfter??current.fen} orientation={orientation} interactive={!answer&&!busy} legalMoves={answer?[]:current.legalMoves} onMove={uci=>play(uci)}
          lastMove={answer?answer.lastMove:current.lastMove??undefined} analysisArrows={arrows}/>}
      {game&&<WalkNav moves={game.moves} ply={view??reach} upto={reach} onPosition={position}/>}
    </section>
    <aside className="coach-column">
      {browsing?<>
        <section className="panel lesson-question" aria-label="Mosse già giocate">
          <span className="eyebrow">PARTITA {walk.game} · RIVEDI LE MOSSE GIÀ GIOCATE</span>
          {view===0&&<p>{walk.summary}</p>}
          <div className="lesson-actions"><button className="primary" onClick={()=>setView(null)}>{answer?'Torna alla posizione attuale →':'Torna alla mossa da indovinare →'}</button></div>
        </section>
        {viewed&&<MovePanel walk={walk} move={viewed}/>}
      </>:<>
      <section className="panel lesson-question" aria-label="Segui la partita">
        <span className="eyebrow">PARTITA {walk.game} · MOSSA {current.number} DI {current.total}{current.lesson?' · LEZIONE':''}</span>
        <p className="lesson-line">{current.line||'Posizione iniziale'}</p>
        {current.replies.map(r=><div key={r.ply} className="walk-reply"><b>{r.white?'Il Bianco':'Il Nero'} gioca {moveName(r)}.</b> {r.note}
          <small> Stockfish: {judgement(r.engine,r.white?'w':'b')}.</small></div>)}
        <h3>{current.question}</h3>
        {shown>0&&<ol className="lesson-hints" aria-label="Indizi">{current.hints.slice(0,shown).map(h=><li key={h}>{h}</li>)}</ol>}
        {!answer&&<div className="lesson-actions">
          {shown<current.hints.length&&<button disabled={busy} onClick={()=>setShown(shown+1)}>Indizio {shown+1} di {current.hints.length}</button>}
          <button disabled={busy} title="Vedi la mossa della partita e la sua spiegazione: non conta nel punteggio" onClick={show}>Mostra la mossa</button></div>}
        {!answer&&<p className="footnote">Gioca la mossa che sceglieresti per {side}.</p>}
        {answer&&<div role="status" className={answer.success||answer.shown?'notice':'alert'}><span><b>{answer.shown?'→':answer.success?'✓':'✗'} {answer.move}: {answer.verdictLabel}.</b> {answer.note??''}</span></div>}
        <div className="lesson-actions">
        {answer&&!answer.counted&&<p className="footnote">Secondo tentativo: non cambia il punteggio.</p>}
        {answer&&!finished&&answer.nextPly!==null&&<button className="primary" disabled={busy} onClick={()=>go(answer.nextPly!)}>Continua →</button>}
        {finished&&<button className="primary" disabled={busy} onClick={restart}>Ricomincia la partita</button>}
        {answer&&<button disabled={busy} onClick={()=>{setAnswer(null);setShown(0)}}>{answer.shown?'Prova a giocarla':'Riprova questa mossa'}</button>}
        <button disabled={busy} title="Il percorso resta salvato: lo riprendi dall’elenco" onClick={onExit}>{answer?'Tutte le lezioni':'Interrompi'}</button>
        {answer&&onPlayFrom&&<button className="play-from" disabled={busy} title="Nuova partita contro Maia dalla posizione di questa mossa, prima della risposta: il percorso resta salvato" onClick={()=>onPlayFrom(current.fen,current.turn,`Segui la partita ${walk.game} di Chernev, mossa ${current.number}${current.turn==='w'?'.':'…'}`)}>Gioca da qui col {current.turn==='w'?'Bianco':'Nero'}</button>}
        </div>
        {error&&<p role="alert">{error}</p>}
      </section>
      {answer&&<>
        <section className="panel lesson-book" aria-label="Idea del libro">
          <span className="eyebrow">L’IDEA · PARTITA {walk.game}, P. {answer.page}</span>
          <h3>Nella partita: {answer.played}</h3>
          <p>{answer.explanation}</p>
          {answer.bookIdea&&<p className="footnote">{answer.bookIdea}</p>}
        </section>
        <section className="panel lesson-engine" aria-label="Valutazione di Stockfish">
          <span className="eyebrow">STOCKFISH · PROFONDITÀ {answer.engine.depth}</span>
          <p>{answer.shown?<>Mossa della partita {answer.played}: <b>{objectiveScore(answer.engine.played,current.turn)}</b> · {answer.engine.played.label}.</>
            :<>La tua mossa {answer.move}: <b>{objectiveScore(answer.engine.move,current.turn)}</b> · {answer.engine.move.label}{answer.engine.move.live?' (analisi rapida)':''}.
            {answer.move!==answer.played&&<> Mossa della partita {answer.played}: <b>{objectiveScore(answer.engine.played,current.turn)}</b> · {answer.engine.played.label}.</>}</>} Migliore per il motore: <b>{answer.engine.lines[0].san} {objectiveScore(answer.engine.lines[0],current.turn)}</b>.</p>
          {answer.engineNote&&<p className="lesson-disagree">{answer.engineNote}</p>}
          {answer.moves.length>1&&<table className="lesson-moves"><thead><tr><th>Mossa</th><th>Giudizio</th><th>Motore</th></tr></thead>
            <tbody>{answer.moves.map(m=><tr key={m.san} className={m.san===answer.move&&!answer.shown?'chosen':''}><td>{m.san}</td><td><span className={`kind-tag lesson-verdict-${m.verdict}`}>{VERDICT[m.verdict]}</span> {m.note}</td><td>{objectiveScore(m,current.turn)}</td></tr>)}</tbody></table>}
          <p className="footnote"><ScoreNote/></p>
        </section>
        {finished&&<section className="panel walk-end" aria-label="Fine della partita">
          <span className="eyebrow">FINE · {answer.result}</span>
          {answer.tail.map(r=><p key={r.ply}><b>{moveName(r)}</b> {r.note}</p>)}
          {answer.ending&&<p>{answer.ending}</p>}
          <h3>Hai trovato {run.found} mosse su {run.total-run.shown}{run.fromNumber>1?` (dalla mossa ${run.fromNumber})`:''} al primo tentativo, {run.clean} senza indizi.</h3>
          {run.shown>0&&<p className="footnote">{run.shown===1?'Una mossa mostrata':`${run.shown} mosse mostrate`} senza indovinare: non contano.</p>}
        </section>}
      </>}
      </>}
      <p className="footnote lesson-citation">{answer?.citation??citation(walk)}</p>
    </aside>
  </div>
}
