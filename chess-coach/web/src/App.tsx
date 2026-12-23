import { useEffect, useMemo, useRef, useState } from 'react'
import { Chess } from 'chess.js'
import Board, {type AnalysisArrow} from './Board'
import Drills from './Drills'
import BlunderPrevention from './BlunderPrevention'
import Problems, {themeLabel} from './Problems'
import TutorPanel from './TutorPanel'
import FinalReview from './FinalReview'
import RatingPanel from './RatingPanel'
import DecisionQuality from './DecisionQuality'
import LearningProgress from './LearningProgress'
import PerformanceProgress from './PerformanceProgress'
import PositionJudgment from './PositionJudgment'
import {SolutionNote} from './FailureDiagnosis'
import FindAlternative from './FindAlternative'
import StuckButton from './StuckButton'
import AlternativeProgress from './AlternativeProgress'
import GapsProgress from './GapsProgress'
import OpeningRepertoire from './OpeningRepertoire'
import Visualization from './Visualization'
import SafetyCheck from './SafetyCheck'
import Pressure from './Pressure'
import Today,{type TodayStep} from './Today'
import SeriousSetup,{SeriousCorrection,useSerious} from './SeriousGame'
import Lessons from './Lessons'
import MoveReview from './MoveReview'
import BlunderAlert from './BlunderAlert'
import MoveHistory from './MoveHistory'
import PanelTabs from './PanelTabs'
import PuzzleFeedback from './PuzzleFeedback'
import TrainingPlan from './TrainingPlan'
import ImportGames from './ImportGames'
import {usePuzzleComparison} from './usePuzzleComparison'
import MistakeHistory from './MistakeHistory'
import StubbornPuzzle from './StubbornPuzzle'
import PuzzleCode from './PuzzleCode'
import NoteForm from './study/NoteForm'
import CandidatesProgress from './CandidatesProgress'
import {useTrainingMove} from './useTrainingMove'
import ChessInsights from './ChessInsights'
import EvaluationChart from './EvaluationChart'
import PgnExport from './PgnExport'
import LichessAnalysis from './LichessAnalysis'
import ExerciseSource from './ExerciseSource'
import {objectiveScore} from './evalText'
import {useMoveTime} from './useMoveTime'
import PlayerBar,{material} from './PlayerBar'
import EvalBar,{whiteValue,type BarValue} from './EvalBar'
import {gameOutcome} from './gameOutcome'
import {usePositionEval} from './usePositionEval'
import {useBoardSettings} from './boardSettings'
import {FlipBoardButton,resetBoardFlip,useBoardFlip,useBoardOrientation,useFlipShortcut} from './boardFlip'
import BoardSettingsMenu from './BoardSettingsMenu'
import ReviewSummary from './ReviewSummary'
import GameArchive,{type Saved} from './GameArchive'
import InfoNote from './InfoNote'
import BarList from './BarList'
import Icon from './icons'
import {classifyMove,markMove} from './moveClass'
import {evaluationSeries} from './evaluationSeries'
import {useMoveSuggestion,SuggestionBox} from './MoveSuggestion'
import Study from './study/Study'
import {ExamProgress} from './study/MockExam'
import type {StudySection,Refutation} from './study/types'
import { api } from './api'
import { maia, SELECTIONS, FULL_SELECTION, type Prediction, type Selection } from './engine/maia'
import { paceServerReply } from './engine/play'
import OpponentChoice,{useOpponents,experimentalRange,type Engine} from './OpponentChoice'
import {ShowLine} from './MistakeExplanation'
import {pieceLabels,usePieceMoves} from './pieceOdds'
import type { Game, Color, Exercise, Attempt, Profile, Analysis, Evaluation, PuzzleSession, PuzzleHint, Practice, PuzzlePhase } from './types'

type Tab = 'schedule' | 'judge' | 'play' | 'review' | 'drill' | 'train' | 'problems' | 'visual' | 'safety' | 'pressure' | 'lessons' | 'progress' | 'archive' | 'prevention' | 'study' | 'alternative'
const AUTO_HINT_AFTER=2 // wrong tries after which the first hint is shown without asking
const PHASE_LABELS:Record<PuzzlePhase,string>={opening:'Apertura',middlegame:'Mediogioco',endgame:'Finale'}
const initialFen = new Chess().fen()
const openingMoves = new Chess().moves({verbose:true}).map(m=>m.from+m.to)
const navigation:[Tab,string,boolean][]=[['schedule','Allenamento',true],['play','Gioca',true],['review','Rivedi',true],['train','Puzzle',true],['pressure','Cosa è cambiato?',false],['safety','È sicura?',false],['prevention','Blunder prevention',false],['drill','Drill',false],['progress','Progressi',false],['archive','Partite',false]]
// Kept whole, out of the way: closed under «Altri esercizi» until one is open.
const others:[Tab,string][]=[['alternative','Trova un’alternativa'],['problems','Problemi'],['lessons','Mossa per mossa'],['study','Studio'],['judge','Valuta la posizione'],['visual','Visualizza']]
const levels=[600,800,1100,1400,1700,2000,2300]
const selectionHelp:Record<Selection,string>={
  'sample-full-distribution':'Sorteggio su tutte le mosse con le probabilità di Maia: varia molto, ma prima o poi esce anche una svista rara.',
  'temperature-0.7-top-p-0.95':'Temperatura 0,7 e top-p 0,95: privilegia le mosse frequenti ed esclude quelle rarissime. Nelle prime 5 mosse sceglie fra tutte le mosse di Maia, così le aperture cambiano.',
  'temperature-0.4-top-p-0.8':'Temperatura 0,4 e top-p 0,8: quasi sempre una delle due o tre mosse più probabili. Nelle prime 5 mosse sceglie fra tutte le mosse di Maia, così le aperture cambiano.',
  'top-move':'Sempre la mossa più probabile: nessuna varietà, anche in apertura; gioca più forte del livello indicato.',
}
const titles: Record<Tab, string> = {schedule:'Allenamento di oggi',judge:'Valuta la posizione',alternative:'Trova un’alternativa',study:'Studio',prevention:'Blunder prevention',play:'Gioca contro Maia',review:'Rivedi la partita',drill:'Drill',train:'Puzzle dalle tue partite',problems:'Problemi da partite reali',visual:'Visualizzazione',safety:'È sicura?',pressure:'Cosa è cambiato?',lessons:'Ragionamento mossa per mossa',progress:'Progressi',archive:'Partite'}
const subtitles: Record<Tab, string> = {judge:'Dai la tua valutazione prima del motore, poi scopri da dove vengono i punti di Stockfish.',pressure:'Prima di pensare alla tua mossa: che cosa fa l’ultima mossa dell’avversario?',safety:'Prima di muovere: la mossa è sicura, o c’è una risposta che la punisce?',visual:'Segui a mente le mosse di una tua partita e rispondi su dove portano.',lessons:'Lezioni guidate da partite commentate in un libro: scegli la mossa, poi confronta l’idea del libro con Stockfish.',schedule:'Ripassi in scadenza e nuove posizioni tratte dalle tue partite.',alternative:'Quando tutte le mosse sembrano perdere: cerca da solo una mossa che tenga la partita, con aiuti solo su richiesta.',study:'Flashcard, quiz, esami di prova e quaderno degli errori costruiti dalle tue partite.',prevention:'Trova una mossa sicura nelle posizioni in cui hai commesso un blunder.',play:'Maia gioca come un avversario umano del livello che scegli.',review:'Confronta ogni mossa con Stockfish e con la scelta più probabile di Maia.',drill:'Gioca un’apertura, un finale o una tua posizione critica contro Maia.',train:'Ritrova la mossa giusta nelle posizioni in cui avevi sbagliato.',problems:'Problemi tattici del database Lichess, divisi per fasce di rating.',progress:'Errori, ripassi e temi ricorrenti nelle partite analizzate.',archive:'Apri una partita per riprenderla o rivederla.'}
function position(game: Game, ply: number) {
  const board = new Chess(game.initialFen)
  for (const move of game.moves.slice(0, ply)) board.move({from:move.slice(0,2),to:move.slice(2,4),promotion:move[4]})
  return board
}
/** "16. Bb3": the move played from the position after `ply` half-moves, the one Review compares. */
function nextMove(game: Game, ply: number) {
  if (ply >= game.moves.length) return null
  const board = position(game, ply), number = board.moveNumber(), dot = board.turn() === 'w' ? '.' : '…', uci = game.moves[ply]
  return `${number}${dot} ${board.move({from:uci.slice(0,2),to:uci.slice(2,4),promotion:uci[4]}).san}`
}
/** Full-move number of the half-move `ply`: White and Black share it, as in "16. Bb3 Rfe8". */
/** Title of a game started from another one's position: the source by its number, so «Da» never piles up. */
function fromTitle(prefix:string,number:number|null|undefined,title:string,move:number,turn:Color){
  return `${prefix} ${number!=null?`#${number}`:`«${title}»`}, mossa ${move} ${turn==='w'?'del Bianco':'del Nero'}`
}

function moveNumber(game: Game, ply: number) {
  const [, side, , , , number] = game.initialFen.split(' ')
  return Number(number || 1) + Math.floor((ply + (side === 'b' ? 1 : 0)) / 2)
}
/** A game Play can resume: against an engine or a drill, and not over. */
function ongoing(game: Game) { return ['maia','stockfish','drill'].includes(game.source) && !game.result }
function score(evaluation: Evaluation) { return evaluation.mate !== null ? `Matto ${evaluation.mate > 0 ? '+' : ''}${evaluation.mate}` : (evaluation.cp / 100).toFixed(2) }

export default function App({onLogout}:{onLogout?:(()=>void)|null}={}) {
  const [entrySection] = useState<Tab|null>(()=>{
    const section=new URLSearchParams(window.location.search).get('section')
    return section&&['schedule','prevention','archive','drill','progress','study','problems','visual','safety','pressure','judge','lessons','alternative'].includes(section)?section as Tab:null
  })
  const [drillView,setDrillView]=useState<'catalog'|'convert'>('catalog'),[othersOpen,setOthersOpen]=useState(false)
  const [tab, setTab] = useState<Tab>(entrySection??'play')
  const [reviewTab,setReviewTab] = useState('moves')
  // Where a click on a listed mistake came from, so the Moves panel can lead back to the list.
  const [reviewReturn,setReviewReturn] = useState<{tab:'quality'|'final';ply:number}|null>(null)
  const [arrowSources,setArrowSources]=useState({stockfish:true,maia:true,played:true})
  // Review: a selected piece shows Maia's probability for each of its moves, coloured by Stockfish's verdict.
  const [pieceOdds,setPieceOdds]=useState(true),[pieceSquare,setPieceSquare]=useState<string|null>(null)
  const [game, setGame] = useState<Game | null>(null)
  // A finished or non-playable game set aside on entering Play: Play opens on a fresh board, Review gets it back.
  const parked=useRef<Game|null>(null)
  const [saved, setSaved] = useState<Saved[]>([])
  const [profile, setProfile] = useState<Profile | null>(null)
  const [exercises, setExercises] = useState<Exercise[]>([])
  const [exercise, setExercise] = useState<Exercise | null>(null)
  const [attempt, setAttempt] = useState<Attempt | null>(null)
  const [session, setSession] = useState<PuzzleSession | null>(null)
  const [hints, setHints] = useState<PuzzleHint[]>([]), [hintsDone, setHintsDone] = useState(false), [autoHint, setAutoHint] = useState(false)
  // Puzzle session whose solution request opened the self-diagnosis.
  const [noting,setNoting]=useState<string|null>(null)
  const puzzleMotion=useTrainingMove((exercise?.id??'')+':'+(session?.id??''))
  const puzzleMove=puzzleMotion.move
  const puzzleComparison=usePuzzleComparison(exercise,session?.id,tab==='train'&&!!attempt?.success)
  // Free retry from the start once the puzzle is closed: Stockfish checks the moves, nothing is recorded.
  const [practice,setPractice]=useState<{session:string;result:Practice|null}|null>(null)
  const practicing=!!session&&!!attempt?.closed&&practice?.session===session.id
  const puzzleComparing=puzzleComparison.visible&&!practicing
  const [puzzleFilter,setPuzzleFilter]=useState<{phase:string;theme:string}>({phase:'',theme:''})
  const allDue=exercises.filter(ex=>new Date(ex.dueAt).getTime()<=Date.now())
  // The filters narrow the list, the first puzzle opened and Next puzzle alike.
  const dueExercises=allDue.filter(ex=>(!puzzleFilter.phase||ex.phase===puzzleFilter.phase)&&(!puzzleFilter.theme||ex.theme===puzzleFilter.theme))
  const filtering=!!(puzzleFilter.phase||puzzleFilter.theme)
  const [completedPuzzles,setCompletedPuzzles]=useState<string[]>([])
  const [color, setColor] = useState<Color|'random'>('w')
  const [moreOpen,setMoreOpen]=useState(false)
  const [elo, setElo] = useState(600)
  // Engine for the next game only: the current game keeps the one it started with.
  const [engine, setEngine] = useState<Engine>(()=>localStorage.getItem('sparringmate-engine')==='experimental'?'experimental':'maia')
  const opponents=useOpponents(tab==='play')
  // Persist the explicit choice; an unavailable service must not silently switch engines.
  useEffect(()=>{localStorage.setItem('sparringmate-engine',engine)},[engine])
  // Maia move selection for the next game; stored per game, so a running game keeps its own.
  const [selection,setSelection]=useState<Selection>(()=>{try{const saved=localStorage.getItem('sparringmate-selection');return saved&&saved in SELECTIONS?saved as Selection:FULL_SELECTION}catch{return FULL_SELECTION}})
  useEffect(()=>{try{localStorage.setItem('sparringmate-selection',selection)}catch{/* storage unavailable */}},[selection])
  useEffect(()=>{if(engine==='experimental'&&opponents.status?.available){const [low,high]=experimentalRange(opponents.status);setElo(value=>Math.min(high,Math.max(low,value)))}},[engine,opponents.status])
  const eloRange:[number,number]=engine==='experimental'?experimentalRange(opponents.status):[600,2600]
  // «Partita seria»: the choice is remembered; the level is the proposed one unless another is picked for the next game.
  const [seriousMode,setSeriousMode]=useState(()=>localStorage.getItem('sparringmate-serious')==='1')
  useEffect(()=>{try{localStorage.setItem('sparringmate-serious',seriousMode?'1':'0')}catch{/* storage unavailable */}},[seriousMode])
  const [serious,setSerious]=useSerious(tab==='play',`${game?.id}:${game?.result}:${game?.analysis?.createdAt}`)
  const [seriousPick,setSeriousPick]=useState<number|null>(null)
  const seriousLevel=seriousPick??serious?.level??800
  // While it lasts nothing helps: the server refuses the same requests that these screens hide.
  const seriousRunning=!!game?.serious&&!game.result
  // While the reason of a lost serious game is missing, the empty board of Play shows the move to explain.
  const mistake=tab==='play'&&!game&&seriousMode&&serious?.last?.state==='cause'?serious.last.error:null
  // The step «Partita seria» of the day leads to the panel to use: from Play itself nothing else would change on the page.
  const [seriousStep,setSeriousStep]=useState(false)
  useEffect(()=>{
    if(!seriousStep)return
    if(tab!=='play'||seriousRunning){setSeriousStep(false);return}
    if(!serious)return
    const panel=document.querySelector<HTMLElement>(serious.last?.state==='cause'?'.serious-correction':'.play-setup')
    panel?.scrollIntoView({block:'nearest'});panel?.focus({preventScroll:true});setSeriousStep(false)
  },[seriousStep,tab,serious,seriousRunning])
  // Whether the settings of the panel can start a game now.
  const cannotStart=seriousMode?!serious||!!serious.open:engine==='experimental'&&!opponents.status?.available
  const [busy, setBusy] = useState(false)
  const [botThinking, setBotThinking] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [maiaStatus, setMaiaStatus] = useState(maia.status)
  const [stockfish, setStockfish] = useState('Connessione…')
  const [cursor, setCursor] = useState(0)
  const [playPosition,setPlayPosition]=useState<{id:string;ply:number}|null>(null)
  const [jobId, setJobId] = useState<string | null>(null)
  const [progress, setProgress] = useState(0)
  const [prediction, setPrediction] = useState<Prediction | null>(null)
  const [predictionKey,setPredictionKey] = useState('')
  const [predictionError,setPredictionError] = useState('')
  const [reviewElo,setReviewElo] = useState(1500)
  const [requestedPrevention,setRequestedPrevention]=useState<string|null>(null)
  // «Trova un’alternativa»: the episode open in its section, and the one opened from a live game inside Play.
  const [alternativeEpisode,setAlternativeEpisode]=useState<string|null>(null)
  const [guided,setGuided]=useState<string|null>(null)
  const [showImport, setShowImport] = useState(()=>new URLSearchParams(window.location.search).get('import')==='pgn')
  const [retry, setRetry] = useState(0)
  const [requestedDrill,setRequestedDrill] = useState<string|null>(null)
  const [requestedLine,setRequestedLine] = useState<string|null>(null)
  // Where a Stockfish refutation game was opened from, to offer the way back.
  const [refutationOrigin,setRefutationOrigin]=useState<{gameId:string;kind:'puzzle'|'prevention'|'study';targetId:string;san:string}|null>(null)
  const [studySection,setStudySection]=useState<StudySection>(()=>{try{return (localStorage.getItem('chess-coach-study-section') as StudySection)||'cards'}catch{return 'cards'}})
  const [studyGame,setStudyGame]=useState<string|null>(null)
  function showStudySection(section:StudySection){setStudySection(section);try{localStorage.setItem('chess-coach-study-section',section)}catch{/* storage unavailable */}}
  const currentGame = useRef<Game | null>(null)
  const watchedJobs=useRef(new Set<string>())
  const botController = useRef<AbortController | null>(null)
  currentGame.current = game
  const moveTime=useMoveTime(game,tab==='play'&&!!game&&!game.result&&!jobId)

  async function refresh() {
    const [games, skills, drills] = await Promise.all([api<Saved[]>('/games'),api<Profile>('/profile'),api<Exercise[]>('/exercises')])
    setSaved(games); setProfile(skills); setExercises(drills)
  }
  function keepGame(next: Game, newTurn=false) { if(newTurn)moveTime.begin(next); parked.current=null; setGame(next); localStorage.setItem('chess-coach-game', next.id) }
  function fail(reason: unknown) { setError(reason instanceof Error ? reason.message : 'Operazione non riuscita') }
  /** Archive, profile and exercises refreshed without holding the board: the profile alone can take seconds. */
  function refreshLater() { refresh().catch(fail) }
  useEffect(() => {
    maia.onStatus = setMaiaStatus
    Promise.all([refresh(), api<{stockfish:string}>('/health').then(h => setStockfish(h.stockfish))]).catch(fail)
    const id = localStorage.getItem('chess-coach-game')
    if (id) api<Game>('/games/' + id).then(g => { keepGame(g); setCursor(g.version); if(!entrySection)setTab('review'); else if(entrySection==='play'&&!ongoing(g)){parked.current=g;setGame(null)} }).catch(()=>localStorage.removeItem('chess-coach-game'))
    return () => { maia.onStatus = () => {} }
  }, [])

  useEffect(() => {
    if (!game || busy || game.result || game.resignOffer || (game.source !== 'maia' && game.source !== 'stockfish') || game.turn === game.playerColor || tab !== 'play' || jobId) return
    let cancelled = false
    const controller = new AbortController()
    botController.current = controller
    const snapshot = game
    setBotThinking(true)
    ;(async () => {
      let updated: Game
      if (snapshot.source === 'stockfish') updated = await api<Game>(`/games/${snapshot.id}/engine-move`, {version:snapshot.version, revision:snapshot.revision})
      else if (snapshot.engine === 'experimental') updated = await paceServerReply(()=>api<Game>(`/games/${snapshot.id}/policy-move`, {version:snapshot.version, revision:snapshot.revision}), controller.signal)
      else updated = await paceServerReply(()=>api<Game>(`/games/${snapshot.id}/maia-move`, {version:snapshot.version, revision:snapshot.revision, elapsed_seconds:moveTime.elapsed(snapshot)}), controller.signal)
      if (!cancelled && !controller.signal.aborted && currentGame.current?.id === snapshot.id) keepGame(updated,true)
    })().catch(e => { if (!cancelled && !controller.signal.aborted) fail(e) }).finally(()=> { if (!cancelled) setBotThinking(false) })
    return () => { cancelled = true; controller.abort(); setBotThinking(false) }
  }, [game?.id, game?.version, game?.revision, game?.resignOffer, tab, retry, jobId, busy])

  useEffect(()=>{
    const id=game?.analysisJobId
    if(id&&!jobId&&!watchedJobs.current.has(id)){
      watchedJobs.current.add(id);setJobId(id);setProgress(0)
      setNotice(game?.result?'Partita conclusa: analisi automatica in corso. Gli esercizi saranno disponibili al termine.':'Analisi della partita in corso. Gli esercizi saranno disponibili al termine.')
    }
  },[game?.analysisJobId,jobId])

  useEffect(() => {
    if (!jobId) return
    watchedJobs.current.add(jobId)
    let stopped = false
    let timer: ReturnType<typeof setTimeout>
    async function poll() {
      try {
        const job = await api<{status:string; progress:number; gameId:string; result?:Analysis; error?:string}>('/jobs/'+jobId)
        if (stopped) return
        setProgress(job.progress)
        if (job.status === 'complete') {
          const updated = await api<Game>('/games/'+job.gameId)
          if (currentGame.current?.id === updated.id) { keepGame(updated); setCursor(job.result?.moves?.[0]?.ply ?? job.result?.decisions[0]?.ply ?? updated.version) }
          setJobId(null); setNotice('Revisione pronta. Le posizioni adatte sono disponibili in Puzzle e Blunder prevention.'); await refresh()
        } else if (job.status === 'failed') { throw new Error(job.error || 'Analisi non riuscita') }
        else timer = setTimeout(poll, 500)
      } catch (e) { if (!stopped) { fail(e); setJobId(null) } }
    }
    poll()
    return () => { stopped = true; clearTimeout(timer) }
  }, [jobId])

  // Review analyses: a running serious game opens in Play, from the archive, from the menu and on reload alike.
  useEffect(()=>{if(tab==='review'&&seriousRunning){setTab('play');setNotice('Partita seria in corso: la revisione si apre quando finisce.')}},[tab,seriousRunning])
  const playPly=game?playPosition?.id===game.id?Math.min(playPosition.ply,game.moves.length):game.moves.length:0
  const browsingHistory=tab==='play'&&!!game&&playPly<game.moves.length
  function showPlayPosition(ply:number){if(game)setPlayPosition(ply>=game.moves.length?null:{id:game.id,ply:Math.max(0,ply)})}
  const reviewBoard = game ? position(game, cursor) : new Chess()
  const puzzleBoard=exercise?new Chess(exercise.fen):null
  if(puzzleBoard&&puzzleMove&&!puzzleComparing)puzzleBoard.move({from:puzzleMove.slice(0,2),to:puzzleMove.slice(2,4),promotion:puzzleMove[4]})
  const nextPuzzle=dueExercises.find(ex=>ex.id!==exercise?.id&&!completedPuzzles.includes(ex.id))
  const boardFen = tab === 'train' && puzzleBoard ? puzzleBoard.fen() : tab === 'review' ? reviewBoard.fen() : browsingHistory && game ? position(game,playPly).fen() : game?.fen || mistake?.fen || initialFen
  const orientation: Color = tab === 'train' && exercise ? exercise.turn : game?.playerColor || mistake?.color || (color==='b'?'b':'w')
  // No game in Play: playing White, the first move on the starting board starts one with the panel's settings.
  const freshStart = tab === 'play' && !game && !mistake && color !== 'b' && !botThinking && !cannotStart
  const legal = tab === 'train' ? exercise?.legalMoves || [] : freshStart ? openingMoves : game?.legalMoves || []
  const canMove = !busy && !jobId && (freshStart || (tab === 'train' ? !!exercise && !!session && (!attempt?.closed || practicing && !practice?.result?.success) : tab === 'play' && !browsingHistory && !!game && !game.result && (game.source === 'maia' || game.source === 'stockfish') && game.turn === game.playerColor && !botThinking))
  const decision = game?.analysis?.decisions.find(d=>d.ply === cursor)
  const visiblePrediction = predictionKey===boardFen+':'+reviewElo?prediction:null
  const reviewMove=tab==='review'&&game?nextMove(game,cursor):null
  const reviewedMove=(game?.analysis?.moves||game?.analysis?.decisions)?.find(d=>d.ply===cursor)
  const inspecting=tab==='review'&&!!game&&pieceOdds
  useEffect(()=>setPieceSquare(null),[boardFen,inspecting])
  const reviewLegal=useMemo(()=>inspecting?reviewBoard.moves({verbose:true}).map(m=>m.from+m.to+(m.promotion??'')):[],[inspecting,boardFen])
  const pieceVerdicts=usePieceMoves(boardFen,inspecting?pieceSquare:null)
  const inspect=inspecting?{square:pieceSquare,labels:pieceSquare?pieceLabels(pieceSquare,reviewLegal,visiblePrediction,pieceVerdicts.moves):[],
    onSelect:(square:string|null)=>setPieceSquare(square&&reviewLegal.some(m=>m.startsWith(square))?square:null)}:undefined
  const moveHint=useMoveSuggestion(tab==='play'&&!browsingHistory&&!seriousRunning?game:null)
  const analysisArrows:AnalysisArrow[]=[]
  const puzzleSolution=attempt?.success?attempt.actual?.pv[0]:undefined
  if(tab==='play'&&game?.fen===boardFen)analysisArrows.push(...moveHint.arrows)
  if(tab==='train'&&puzzleComparing){
    if(puzzleComparison.data?.played)analysisArrows.push({move:puzzleComparison.data.played,source:'played',rank:1})
    if(puzzleSolution)analysisArrows.push({move:puzzleSolution,source:'solution',rank:1})
    // Red is Maia's alone: when Maia would play the solution too, the legend says so instead of a red arrow on it.
    if(puzzleComparison.data?.maia&&puzzleComparison.data.maia!==puzzleSolution)analysisArrows.push({move:puzzleComparison.data.maia,source:'maia',rank:1})
  }
  if(tab==='review'&&reviewedMove?.fen===boardFen){
    if(arrowSources.stockfish)(reviewedMove.stockfishCandidates||[reviewedMove.best]).slice(0,1).forEach((choice,index)=>{if(choice.pv[0])analysisArrows.push({move:choice.pv[0],source:'stockfish',rank:index+1})})
    if(arrowSources.maia)visiblePrediction?.moves.slice(0,1).forEach((choice,index)=>analysisArrows.push({move:choice.uci,source:'maia',rank:index+1}))
    if(arrowSources.played)analysisArrows.push({move:reviewedMove.played,source:'played',rank:1})
  }

  if(mistake?.replyMove)analysisArrows.push({move:mistake.replyMove,source:'stockfish',rank:1})

  const series=useMemo(()=>tab==='review'&&game?evaluationSeries(game):null,[tab,game])
  const point=series?.points.find(p=>p.position===cursor)
  // Review always shows the bar: the setting only hides it while playing and in Puzzle.
  const {evalBar}=useBoardSettings(),showEval=!seriousRunning&&(evalBar||tab==='review')
  const flipped=useBoardFlip(),boardOrientation=useBoardOrientation(orientation)
  useFlipShortcut()
  // Without a saved analysis (live game, unanalysed review) the bar asks Stockfish for a quick evaluation.
  const liveEval=usePositionEval(tab==='play'||tab==='review'?game:null,tab==='review'?cursor:playPly,showEval&&(tab==='play'||tab==='review'&&!point))
  const evalValue:BarValue|null|undefined=!showEval?undefined:tab==='review'?(point?{cp:point.cp,mate:point.mate,mateIn:point.terminal&&point.mate?0:null}:liveEval):tab==='play'&&game?liveEval:tab==='train'&&exercise&&attempt?.closed&&!practicing&&!puzzleComparing?((attempt.success?attempt.actual:attempt.best)?whiteValue((attempt.success?attempt.actual:attempt.best)!,exercise.turn):null):undefined
  const moveBadge=tab==='review'&&reviewedMove?.fen===boardFen&&arrowSources.played?{square:reviewedMove.played.slice(2,4),kind:markMove(classifyMove(reviewedMove),reviewedMove.ply<(game?.opening?.bookPlies??0))}:mistake?{square:mistake.move.slice(2,4),kind:mistake.mark}:undefined
  const shownGame=tab==='play'||tab==='review'?game:null
  const shownPly=tab==='review'?cursor:playPly
  const balance=material(boardFen,shownGame?.initialFen)
  const opponent:Color=orientation==='w'?'b':'w'
  const sideToMove=boardFen.split(' ')[1] as Color
  // Count-up clock, no time control: recorded move times plus the running turn of a side whose times are saved.
  const liveClock=tab==='play'&&!!game&&!game.result&&!browsingHistory&&!jobId&&(game.source==='maia'||game.source==='stockfish')
  const [,setClockTick]=useState(0)
  useEffect(()=>{if(!liveClock)return;const id=setInterval(()=>setClockTick(t=>t+1),1000);return()=>clearInterval(id)},[liveClock])
  function thinkingTime(side:Color){
    if(!shownGame)return null
    const first=shownGame.initialFen.split(' ')[1]
    let total=0,known=false
    ;(shownGame.moveTimes??[]).slice(0,shownPly).forEach((t,i)=>{if(((i%2===0)===(first==='w')?'w':'b')===side&&t!=null){total+=t;known=true}})
    // Stockfish and the experimental engine reply from the server, without a recorded time.
    if(liveClock&&(side===shownGame.playerColor||shownGame.source==='maia'&&shownGame.engine!=='experimental')){
      known=true
      if(side===sideToMove)total+=moveTime.live(shownGame)??0
    }
    return known?total:null
  }
  const opponentName=tab==='train'?'Posizione di allenamento':shownGame?.source==='pgn'?(opponent==='w'?'Bianco':'Nero'):shownGame?.source==='stockfish'?'Stockfish':shownGame?.engineLabel??'Maia'

  useEffect(()=>{
    if(tab!=='review'||!game)return
    const last=game.version
    const key=(event:KeyboardEvent)=>{
      if(event.defaultPrevented||event.altKey||event.ctrlKey||event.metaKey)return
      if((event.target as HTMLElement).closest?.('input,select,textarea,[role=tablist],[contenteditable=true]'))return
      const step=event.key==='ArrowLeft'?-1:event.key==='ArrowRight'?1:0
      if(!step)return
      event.preventDefault();setCursor(c=>Math.max(0,Math.min(last,c+step)))
    }
    window.addEventListener('keydown',key)
    return()=>window.removeEventListener('keydown',key)
  },[tab,game?.id,game?.version])

  useEffect(()=>{setGuided(null)},[game?.id])
  useEffect(()=>{setReviewReturn(null);if(game){setReviewElo(game.elo);setReviewTab(cursor<game.version?'moves':'quality')}},[game?.id])

  const needsPrediction=arrowSources.maia||['moves','insights'].includes(reviewTab)||!!pieceSquare
  useEffect(() => {
    setPrediction(null);setPredictionError('')
    // The red Maia arrow needs the prediction on every review tab, not only in Mosse.
    if (tab !== 'review' || !(needsPrediction) || !game || reviewBoard.isGameOver()) return
    let stale = false
    const controller = new AbortController()
    const timer = setTimeout(() => {
      maia.predict(reviewBoard.fen(),reviewElo,reviewElo,controller.signal).then(p => { if (!stale) {setPrediction(p);setPredictionKey(reviewBoard.fen()+':'+reviewElo)} }).catch(e=> { if (!stale) setPredictionError(e.message) })
    }, 150)
    return () => {stale = true; controller.abort(); clearTimeout(timer)}
  }, [tab, boardFen, reviewElo, retry, needsPrediction])

  async function startGame(firstMove?: string) {
    if ((game?.source === 'maia'||game?.source === 'stockfish') && !game.result && !window.confirm(`Vuoi iniziare una nuova partita contro ${!seriousMode&&engine==='experimental'?'lo Sperimentale':'Maia'} a livello ${seriousMode?seriousLevel:elo}? La partita attuale resterà salvata e potrai riprenderla dall’archivio.`)) return
    setBusy(true); setError(''); setNotice('')
    try {
      const next = await api<Game>('/games',{color:firstMove?'w':color==='random'?(Math.random()<.5?'w':'b'):color,...(seriousMode?{elo:seriousLevel,serious:true}:{elo,engine,move_selection:engine==='maia'?selection:undefined})})
      keepGame(next,true); setTab('play'); setCursor(0); setSeriousPick(null)
      if (firstMove) keepGame(await api<Game>(`/games/${next.id}/moves`,{move:firstMove,version:next.version,revision:next.revision,actor:'human',elapsed_seconds:moveTime.elapsed(next)}),true)
      refreshLater(); if(seriousMode||engine==='maia')maia.load().catch(fail)
    }
    catch (e) {fail(e)} finally {setBusy(false)}
  }
  /** New game against Maia from a position of the shown game; the user plays the side at the bottom of the board. */
  async function playFrom(source:Game,ply:number){
    const board=position(source,ply)
    await playFromFen(board.fen(),boardOrientation,source.source==='maia'?source.elo:elo,fromTitle('Dalla partita',source.number,source.title,board.moveNumber(),board.turn()),source.id)
  }
  async function playFromFen(fen:string,color:Color,gameElo:number,title:string,sourceId?:string){
    if ((game?.source === 'maia'||game?.source === 'stockfish') && !game.result && game.id !== sourceId && !window.confirm('Vuoi iniziare una nuova partita? La partita attuale resterà salvata e potrai riprenderla dall’archivio.')) return
    setBusy(true); setError(''); setNotice('')
    try {
      const next = await api<Game>('/games',{color,elo:gameElo,fen,title:title.slice(0,160),move_selection:selection})
      keepGame(next,true); resetBoardFlip(); setPlayPosition(null); setTab('play'); setCursor(0); refreshLater(); maia.load().catch(fail)
    } catch (e) {fail(e)} finally {setBusy(false)}
  }
  /** After a correct puzzle move, a new game against Maia from the position on the board, Maia to move. */
  function playAfterPuzzle(ex:Exercise){
    const move=puzzleMove??attempt?.actual?.pv[0]
    if(!attempt?.success||!move)return undefined
    const board=new Chess(ex.fen)
    try{board.move({from:move.slice(0,2),to:move.slice(2,4),promotion:move[4]})}catch{return undefined}
    if(board.isGameOver())return undefined
    return {label:'Continua da qui contro Maia',play:()=>void playFromFen(board.fen(),ex.turn,elo,fromTitle('Puzzle dalla partita',ex.gameNumber,ex.gameTitle??ex.theme,Number(ex.fen.split(' ')[5]??1),ex.turn)+' · dopo la soluzione')}
  }
  /** Defend a rejected training move against full-strength Stockfish, starting right after that move. */
  async function playMistake(kind:'puzzle'|'prevention'|'study',targetId:string,mistake:Refutation){
    if ((game?.source === 'maia'||game?.source === 'stockfish') && !game.result && !window.confirm('Vuoi iniziare una nuova partita? La partita attuale resterà salvata e potrai riprenderla dall’archivio.')) return
    const board=new Chess(mistake.fen),number=board.moveNumber(),side=board.turn()==='w'?'.':'…'
    setBusy(true); setError(''); setNotice('')
    try {
      const next = await api<Game>('/games',{color:board.turn(),elo,fen:mistake.fen,opponent:'stockfish',moves:[mistake.move],title:`Confutazione di ${number}${side} ${mistake.san}`})
      keepGame(next,true); setRefutationOrigin({gameId:next.id,kind,targetId,san:mistake.san}); resetBoardFlip(); setPlayPosition(null); setTab('play'); setCursor(0); refreshLater()
    } catch (e) {fail(e)} finally {setBusy(false)}
  }
  async function submitMove(move: string) {
    if (!canMove) return
    if(tab==='train'&&exercise&&session&&practicing){
      const ticket=puzzleMotion.start(move)
      if(ticket===null)return
      setBusy(true);setError('')
      try{
        const result=await api<Practice>(`/exercises/${exercise.id}/practice`,{move,session_id:session.id})
        if(!puzzleMotion.current(ticket))return
        setPractice({session:session.id,result})
        await puzzleMotion.finish(ticket,result.success)
      }catch(e){if(puzzleMotion.current(ticket)){fail(e);await puzzleMotion.finish(ticket,false)}}
      finally{if(puzzleMotion.current(ticket))setBusy(false)}
      return
    }
    // While the player notes candidate moves, a move on the board is a candidate, not a try.
    if(tab==='train'&&exercise&&session){
      const ticket=puzzleMotion.start(move)
      if(ticket===null)return
      setBusy(true);setError('');setAttempt(null)
      try{
        const result=await api<Attempt>(`/exercises/${exercise.id}/attempts`,{move,session_id:session.id,version:session.version})
        if(!puzzleMotion.current(ticket))return
        setAttempt(result);setSession({...session,version:result.version})
        if(result.closed)setCompletedPuzzles(current=>current.includes(exercise.id)?current:[...current,exercise.id])
        // From the second wrong try the first hint, the kind of the point, comes by itself: guessing teaches nothing.
        else if(result.version>=AUTO_HINT_AFTER&&!hints.length){const given=await api<{hints:PuzzleHint[];last:boolean}>(`/exercises/${exercise.id}/hint`,{session_id:session.id});setHints(given.hints);setHintsDone(given.last);setAutoHint(true)}
        await puzzleMotion.finish(ticket,result.closed)
        if(puzzleMotion.current(ticket))await refresh()
      }catch(e){if(puzzleMotion.current(ticket)){fail(e);await puzzleMotion.finish(ticket,false)}}
      finally{if(puzzleMotion.current(ticket))setBusy(false)}
      return
    }
    if (!game) return startGame(move)
    setBusy(true); setError('')
    try {
      if (game) { const next = await api<Game>(`/games/${game.id}/moves`,{move,version:game.version,revision:game.revision,actor:'human',elapsed_seconds:moveTime.elapsed(game)}); keepGame(next,true) }
    } catch (e) {fail(e)} finally {setBusy(false)}
  }
  async function undo(reset=false) {
    if (!game?.canUndo || busy || jobId || browsingHistory) return
    if (reset && !window.confirm('Vuoi ricominciare la partita dalla posizione iniziale? Tutte le mosse giocate verranno annullate.')) return
    botController.current?.abort()
    setBusy(true); setBotThinking(false); setError(''); setNotice('')
    try {
      const next = await api<Game>(`/games/${game.id}/${reset?'reset':'undo'}`, {version:game.version,revision:game.revision})
      keepGame(next,true); setPlayPosition(null); setCursor(next.version); setNotice(reset?'Partita riportata alla posizione iniziale. Tocca a te.':'Ultima mossa annullata. Tocca a te.'); refreshLater()
    } catch (e) {
      fail(e)
      try { const latest = await api<Game>('/games/'+game.id); keepGame(latest); setCursor(latest.version) } catch (e) { fail(e) }
    } finally { setBusy(false) }
  }
  async function applyLevel() {
    if(!game||game.source!=='maia'||game.result||game.elo===elo||busy)return
    setError('')
    try {
      const next=await api<Game>(`/games/${game.id}/level`,{elo,revision:game.revision})
      // Only the level changes: a bot reply may have landed meanwhile, so keep the latest moves.
      setGame(g=>g&&g.id===next.id?{...g,elo:next.elo,title:next.title}:g); setNotice(`Livello cambiato: ${game.engineLabel??'Maia'} ora gioca a ${next.elo}.`)
    } catch(e) {fail(e)}
  }
  async function resign() {
    if(!game||(game.source!=='maia'&&game.source!=='stockfish')||game.result||busy)return
    if(!window.confirm('Vuoi abbandonare la partita? Verrà registrata una sconfitta e, se hai giocato delle mosse, partirà l’analisi automatica.'))return
    botController.current?.abort()
    setBusy(true);setBotThinking(false);setError('')
    try{
      const next=await api<Game>(`/games/${game.id}/resign`,{version:game.version,revision:game.revision})
      keepGame(next);setPlayPosition(null);setCursor(next.version)
      setNotice(next.moves.length?'Hai abbandonato la partita. Avvio dell’analisi automatica.':'Hai abbandonato la partita. Non ci sono mosse da analizzare.')
      await refresh()
    }catch(e){
      fail(e)
      try{keepGame(await api<Game>('/games/'+game.id))}catch(e){fail(e)}
    }finally{setBusy(false)}
  }
  async function answerResignOffer(accept:boolean) {
    if(!game?.resignOffer||busy)return
    setBusy(true);setError('')
    try{
      const next=await api<Game>(`/games/${game.id}/resign-offer`,{version:game.version,revision:game.revision,accept})
      keepGame(next);setCursor(next.version)
      setNotice(accept?`Hai accettato l’abbandono di ${next.engineLabel??'Maia'}. Avvio dell’analisi automatica.`:`Si continua: ${next.engineLabel??'Maia'} gioca la sua mossa.`)
      if(accept)await refresh()
    }catch(e){
      fail(e)
      try{keepGame(await api<Game>('/games/'+game.id))}catch(e){fail(e)}
    }finally{setBusy(false)}
  }
  async function analyze() {
    if (!game) return
    setReviewTab(current=>current==='evaluation'?'evaluation':'moves');setReviewReturn(null)
    setBusy(true); setError(''); setTab('review'); setCursor(game.version)
    try { const result = await api<{jobId:string}>(`/games/${game.id}/analysis`,{}); setProgress(0); setJobId(result.jobId) }
    catch (e) {fail(e)} finally {setBusy(false)}
  }
  function backToList(){
    if(!reviewReturn)return
    const {tab:back,ply}=reviewReturn
    setReviewReturn(null);setReviewTab(back)
    // Once the list is visible again, put the focus (and the scroll) on the mistake just reviewed.
    requestAnimationFrame(()=>{const panel=document.getElementById('review-panel-'+back),item=panel?.querySelector<HTMLElement>(`[data-ply="${ply}"]`)
      if(item){item.focus();item.scrollIntoView({block:'center'})}else panel?.scrollIntoView({block:'start'})})
  }
  async function openGame(id: string, ply?:number) {
    setBusy(true); setError('')
    try {const next = await api<Game>('/games/'+id); keepGame(next); setCursor(ply??next.version); setReviewReturn(null); if(ply!==undefined)setReviewTab('moves'); setTab('review')}
    catch(e){fail(e)} finally {setBusy(false)}
  }
  async function openTraining(kind:'puzzle'|'prevention'|'alternative'|'line',id:string){
    if(kind==='prevention'){setRequestedPrevention(id);setTab('prevention');return}
    if(kind==='line'){setRequestedLine(id);setTab('drill');return}
    if(kind==='alternative'){setAlternativeEpisode(id);setTab('alternative');return}
    try{const ex=await api<Exercise>('/exercises/'+encodeURIComponent(id));await pickExercise(ex)}catch(e){fail(e)}
  }
  function recordPuzzleResult(result:Attempt,move?:string){
    setAttempt(result)
    puzzleMotion.show(result.closed?(result.success?move:result.best?.pv[0])??null:null)
    if(result.closed&&exercise)setCompletedPuzzles(current=>current.includes(exercise.id)?current:[...current,exercise.id])
  }
  async function pickExercise(ex: Exercise) {
    setExercise(ex); setAttempt(null); puzzleMotion.show(null); setSession(null); setHints([]); setHintsDone(false); setAutoHint(false); setNotice(''); setTab('train'); setError(''); setBusy(true)
    try {setSession(await api<PuzzleSession>(`/exercises/${ex.id}/sessions`,{}))}catch(e){fail(e)}finally{setBusy(false)}
  }
  async function puzzleHelp(reveal=false) {
    if(!exercise||!session)return
    setBusy(true)
    try {
      if(reveal){const result=await api<Attempt>(`/exercises/${exercise.id}/reveal`,{session_id:session.id});recordPuzzleResult(result);await refresh()}
      else{const result=await api<{hints:PuzzleHint[];last:boolean}>(`/exercises/${exercise.id}/hint`,{session_id:session.id});setHints(result.hints);setHintsDone(result.last)}
    }catch(e){fail(e)}finally{setBusy(false)}
  }
  // Opening Puzzle before the list has loaded must still start the first due puzzle once it arrives.
  useEffect(()=>{if(tab==='train'&&!exercise&&!busy&&dueExercises[0])void pickExercise(dueExercises[0])},[tab,exercise,busy,dueExercises[0]?.id])
  function openStep(step:TodayStep){
    if(step.id==='reviews'){if(step.next)void openTraining(step.next.kind,step.next.id);else navigate('train')}
    else if(step.id==='serious'){setSeriousMode(true);navigate('play');setSeriousStep(true)}
    else if(step.id==='convert')navigate('drill','convert')
    else navigate(step.id)
  }
  function navigate(next: Tab,drills:'catalog'|'convert'='catalog') {if(busy)return;setMoreOpen(false);setDrillView(drills);setTab(next);if(next==='alternative')setAlternativeEpisode(null); setError(''); setNotice(''); if(next==='play'&&game&&!ongoing(game)){parked.current=game;setGame(null)} if(next==='review'&&!game&&parked.current){const back=parked.current;parked.current=null;setGame(back);setCursor(back.version)} else if(next==='review'&&game)setCursor(game.version); if(next==='train'&&!exercise&&dueExercises[0])pickExercise(dueExercises[0]); refresh().catch(fail)}

  const playFromButton=(source:Game,ply:number)=>{
    const ended=position(source,ply).isGameOver()
    return <button className="play-from" disabled={busy||!!jobId||botThinking||ended} title={ended?'La partita è già conclusa in questa posizione':'Nuova partita contro Maia da questa posizione: giochi il colore in basso (usa ⇅ per cambiarlo)'}
      onClick={()=>void playFrom(source,ply)}>Gioca da qui col {boardOrientation==='w'?'Bianco':'Nero'}</button>
  }
  const othersUsed=others.some(([key])=>key===tab),othersShown=othersOpen||othersUsed
  const opponentBar=<PlayerBar key="opponent" lower={flipped} avatar={tab==='train'?'◎':opponent==='w'?'♔':'♚'} name={opponentName} rating={tab!=='train'&&shownGame?.source!=='pgn'&&shownGame?.source!=='stockfish'?String(game?.elo||(seriousMode?seriousLevel:elo)):undefined}
    detail={tab==='train'?exercise?.theme||'Scegli un esercizio':shownGame?.source==='pgn'?'Partita importata':shownGame?.source==='stockfish'?'Piena forza · cerca la confutazione':`Livello ${game?.elo||(seriousMode?seriousLevel:elo)} · gioco umano`}
    captured={tab==='train'?[]:balance.captured(opponent)} advantage={balance.advantage(opponent)} time={thinkingTime(opponent)} active={!!shownGame&&!shownGame.result&&sideToMove===opponent}
    aside={tab==='play'&&botThinking&&<span className="thinking" role="status">{opponentName} sta pensando…</span>}/>
  const outcome=tab==='play'&&game&&!browsingHistory?gameOutcome(game):null
  const playerBar=<PlayerBar key="player" lower={!flipped} avatar={orientation==='w'?'♙':'♟'} name={tab==='train'?(attempt?.closed?(attempt.success?'Puzzle risolto':'Soluzione del puzzle'):exercise?.turn==='b'?'Muove il Nero':'Muove il Bianco'):'Tu'}
    detail={tab==='play'?(browsingHistory?`Stai rivedendo la posizione dopo ${playPly} semimosse`:outcome?`Partita conclusa · ${outcome.title}`:game?.result?`Partita conclusa · ${game.result}`:!game&&jobId?'Analisi della partita precedente in corso: potrai iniziare al termine':mistake?`La mossa che ha deciso: ${mistake.label}`:freshStart&&canMove?'Muovi un pezzo per iniziare col Bianco':canMove?'Tocca a te · trascina un pezzo o usa due clic':game?'Attendi la risposta':'Pronto per iniziare'):tab==='review'?(reviewMove?`Posizione prima di ${reviewMove}`:'Posizione finale'):attempt?.closed?'Esercizio concluso':'Cerca una buona mossa'}
    captured={tab==='train'?[]:balance.captured(orientation)} advantage={balance.advantage(orientation)} time={thinkingTime(orientation)} active={!!shownGame&&!shownGame.result&&sideToMove===orientation}
    aside={<span className="mode-label">{tab==='play'?((game?game.serious:seriousMode)?'PARTITA SERIA':'PARTITA LIBERA'):tab==='review'?'ANALISI':'ESERCIZIO'}</span>}/>
  return <div className="app-shell">
    <aside className="sidebar">
      <a className="brand" href="#" onClick={e=>{e.preventDefault();navigate('play')}}><span className="brand-mark">♞</span><span>Sparring<span className="brand-light">Mate</span><small>IL TUO SPAZIO DI ALLENAMENTO</small></span></a>
      <nav aria-label="Navigazione principale" className={moreOpen?'more-open':undefined}>{navigation.map(([key,label,primary]) => <button key={key} disabled={busy} data-primary={primary||undefined} className={tab===key?'nav-item active':'nav-item'} onClick={()=>navigate(key)} aria-current={tab===key?'page':undefined}><Icon name={key}/><span className="nav-label">{label}</span>{key==='train'&&!!profile?.due&&<b className="nav-badge">{profile.due}</b>}</button>)}
        <button className="nav-item nav-others" aria-expanded={othersShown} disabled={othersUsed} onClick={()=>setOthersOpen(v=>!v)}><Icon name="more"/><span className="nav-label">Altri esercizi</span></button>
        {othersShown&&others.map(([key,label])=><button key={key} disabled={busy} className={tab===key?'nav-item nav-other active':'nav-item nav-other'} onClick={()=>navigate(key)} aria-current={tab===key?'page':undefined}><Icon name={key}/><span className="nav-label">{label}</span></button>)}
        <button className={`nav-item nav-more ${!navigation.find(([key])=>key===tab)?.[2]?'active':''}`} aria-expanded={moreOpen} onClick={()=>setMoreOpen(v=>!v)}><Icon name="more"/><span className="nav-label">Altro</span></button></nav>
    </aside>
    <main className={'page-'+tab}>
      <header className="topbar"><div className="topbar-title"><span className="crumb">SparringMate <span aria-hidden="true">/</span></span><h1>{tab==='play'&&game?.source==='maia'&&game.engineLabel?`Gioca contro ${game.engineLabel==='Maia'?'Maia':'lo '+game.engineLabel}`:tab==='review'&&game?.number!=null?`${titles[tab]} #${game.number}`:titles[tab]}</h1></div><div className="topbar-actions"><button className="quiet" onClick={()=>setShowImport(!showImport)}>↑ <span className="label-long">Importa </span>PGN</button>{onLogout&&<button className="quiet" aria-label="Esci" title="Esci" onClick={onLogout}>⏻<span className="label-long"> Esci</span></button>}{['play','review','train','drill','prevention','study','problems'].includes(tab)&&<FlipBoardButton/>}<BoardSettingsMenu engine={tab==='play'&&game?.source==='maia'&&game.engineVersion?{label:game.engineLabel??'Maia',version:game.engineVersion}:undefined}/><span className="pill engine-pill">{tab==='play'&&game?.source==='maia'?(game.engineLabel??'Maia'):'Maia'} + Stockfish <span className="status-dot"/></span></div></header>
      {!['play','review','train','prevention','problems'].includes(tab)&&<p className="page-subtitle">{subtitles[tab]}</p>}
      {error&&<div className="alert" role="alert">{error}<button onClick={()=>{setError('');setRetry(x=>x+1)}}>Riprova</button></div>}
      {notice&&<div className="notice" role="status">{notice}</div>}
      {showImport&&<ImportGames onImported={()=>void refresh().catch(fail)} onOpen={id=>void openGame(id)}/>}


      {tab==='schedule'?<><Today onStep={openStep}/><TrainingPlan onJudge={()=>navigate('judge')} onOpen={(kind,id)=>void openTraining(kind,id)} onImport={()=>setShowImport(true)}/></>:tab==='judge'?<PositionJudgment onReview={(id,ply)=>void openGame(id,ply)}/>:tab==='visual'?<Visualization/>:tab==='pressure'?<Pressure onReview={(id,ply)=>void openGame(id,ply)}/>:tab==='safety'?<SafetyCheck onReview={(id,ply)=>void openGame(id,ply)}/>:tab==='lessons'?<Lessons onPlayFrom={(fen,color,title)=>void playFromFen(fen,color,elo,title)}/>:tab==='problems'?<Problems onPlayFrom={(fen,color,title)=>void playFromFen(fen,color,elo,title)}/>:tab==='prevention'?<BlunderPrevention startPositionId={requestedPrevention} onStarted={()=>setRequestedPrevention(null)} onArchive={()=>navigate('archive')} onReview={(id,ply)=>void openGame(id,ply)} onPlayMistake={(id,m)=>void playMistake('prevention',id,m)} onPlayFrom={(fen,color,title)=>void playFromFen(fen,color,elo,title)}/>:tab==='drill'?<Drills initialView={drillView} startTemplateId={requestedDrill} onStarted={()=>setRequestedDrill(null)} startLineId={requestedLine} onLineStarted={()=>setRequestedLine(null)} onReview={g=>{keepGame(g);setCursor(g.version);setTab('review');refresh().catch(fail)}}/>:tab==='progress'?<div className="progress-layout"><PerformanceProgress/><LearningProgress onPractice={()=>navigate('judge')}/><GapsProgress onStudy={()=>navigate('problems')} onPuzzle={id=>void openTraining('puzzle',id)}/><CandidatesProgress/><OpeningRepertoire onReview={(id,ply)=>void openGame(id,ply)} onDrill={id=>{setRequestedDrill(id);setTab('drill')}}/><AlternativeProgress/>
        <section className="panel"><span className="eyebrow">DATI RACCOLTI</span><h2>{profile?.confidence||'Nessun dato'}</h2><div className="stat-tiles"><div><strong>{profile?.games||0}</strong><span>partite salvate</span></div><div><strong>{profile?.attempts||0}</strong><span>tentativi</span></div><div><strong>{profile?.unaidedSuccesses||0}</strong><span>primi tentativi riusciti</span></div></div>{profile?.themes.length?<><h3>Posizioni per tema</h3><BarList items={profile.themes.map(t=>({key:t.theme,label:t.theme,value:t.examples}))}/></>:<p className="empty-text">Analizza una partita per iniziare a raccogliere le tue posizioni di allenamento.</p>}<InfoNote>I successi contano solo il primo tentativo senza aiuti, su esercizi nuovi o in scadenza. Le ripetizioni immediate restano pratica. Non sono ancora una misura di padronanza: servono anche verifiche su posizioni nuove.</InfoNote></section>
        <section className="panel"><h2>Tattica e posizione nelle tue decisioni</h2>{profile?.domains?.length?<BarList items={profile.domains.map(d=>({key:d.kind,label:d.label,value:d.examples}))}/>:null}<InfoNote summary="Come leggere i conteggi">Conteggi di decisioni con peggioramento: le posizioni ripetute sono contate una volta. Indicano cosa rivedere, non una diagnosi di carenze. La categoria posizionale segnala indizi, non una causa dimostrata.</InfoNote></section>
        <ExamProgress/>
      </div>:tab==='study'?<Study games={saved} section={studySection} onSection={showStudySection} gameId={studyGame} onGame={setStudyGame}
        actions={{onPuzzle:id=>void openTraining('puzzle',id),onPrevention:id=>void openTraining('prevention',id),onDrill:id=>{setRequestedDrill(id);setTab('drill')},onPlayMistake:m=>void playMistake('study',studyGame??'',m),onReview:(id,ply)=>void openGame(id,ply)}}/>
      :tab==='archive'?null:tab==='alternative'?<FindAlternative episodeId={alternativeEpisode} onEpisode={setAlternativeEpisode} onReview={(id,ply)=>void openGame(id,ply)} onPlayFrom={(fen,color,title)=>void playFromFen(fen,color,elo,title)}/>
      :tab==='play'&&guided&&game?<FindAlternative embedded episodeId={guided} onEpisode={id=>{if(id)setAlternativeEpisode(id);setGuided(null);if(id)setTab('alternative')}} onClose={()=>setGuided(null)} onReview={(id,ply)=>void openGame(id,ply)} onPlayFrom={(fen,color,title)=>void playFromFen(fen,color,elo,title)} onApplied={next=>{keepGame(next,true);setGuided(null)}}/>
      :<>{tab==='play'&&!(game&&ongoing(game))&&<Today onStep={openStep} disabled={busy} refresh={`${serious?.last?.id}:${serious?.last?.state}:${serious?.open?.id}`}/>}<div className={'training-layout layout-'+tab}>
        <section className="board-column">
          {flipped?playerBar:opponentBar}
          {/* Stockfish bar on the left of the board. */}
          <div className={`board-stage ${evalValue!==undefined?'with-eval':''}`}>
            {/* Over the middle of the board: Maia waits for the answer and must not stop out of sight. */}
            {tab==='play'&&game?.resignOffer&&!game.result&&<div className="resign-offer" role="alertdialog" aria-labelledby="resign-offer-title"><strong id="resign-offer-title">{opponentName} ha manifestato l’intenzione di abbandonare. Accetti?</strong><span>Secondo Stockfish la sua posizione è persa da tre mosse. Se rifiuti, la partita continua e non te lo richiederà per altre dieci mosse.</span><div><button className="primary" disabled={busy} onClick={()=>void answerResignOffer(true)}>Accetta l’abbandono</button><button disabled={busy} onClick={()=>void answerResignOffer(false)}>Continua a giocare</button></div></div>}
            {evalValue!==undefined&&<div className="eval-bars"><EvalBar value={evalValue} orientation={boardOrientation}/></div>}
            <Board inspect={inspect} badge={moveBadge} analysisArrows={analysisArrows} highlights={tab==='train'&&!attempt?.closed?hints.flatMap(h=>h.squares??[]):undefined} reverseMove={tab==='train'&&puzzleMotion.reverse} animateMove={tab==='train'||tab==='play'&&!browsingHistory&&!!game&&game.turn===game.playerColor} fen={boardFen} orientation={boardOrientation} interactive={canMove} legalMoves={legal} onMove={submitMove} lastMove={tab==='train'?(puzzleComparing?undefined:puzzleMotion.move||puzzleMotion.phase!=='idle'?puzzleMotion.lastMove:exercise?.lastMove??undefined):tab==='play'?game?game.moves[playPly-1]:mistake?.move:tab==='review'&&game&&cursor>0?game.moves[cursor-1]:undefined}/>
          </div>
          {flipped?opponentBar:playerBar}
          {tab==='play'&&game?.source==='maia'&&<div className="current-opponent" aria-label="Motore della partita">
            <strong>Partita attuale: {game.engineLabel??'Maia'} · livello {game.elo}{(game.engine??'maia')==='maia'&&` · scelta ${SELECTIONS[(game.moveSelection as Selection)??FULL_SELECTION]?.label??game.moveSelection}`}</strong>
          </div>}
          {outcome&&<div className={`game-over game-over-${outcome.tone}`} role="status"><strong>{outcome.title}</strong><span>{outcome.detail}</span></div>}
          {tab==='play'&&game&&<div className="board-actions">{!browsingHistory&&!seriousRunning&&<BlunderAlert game={game}/>}{!game.result&&!seriousRunning&&<button className="primary" title="Nuova partita con livello, colore e motore scelti nel pannello" disabled={busy||!!jobId||botThinking||cannotStart} onClick={()=>void startGame()}><span aria-hidden="true">＋</span> Nuova partita</button>}{!game.serious&&<><button title={`Ritorna alla tua ultima scelta e annulla anche la risposta di ${game.source==='stockfish'?'Stockfish':game.engineLabel??'Maia'}.`} disabled={!game.canUndo||busy||!!jobId||browsingHistory} onClick={()=>void undo()}><span aria-hidden="true">↶</span> Annulla ultima mossa</button><button title="Riporta la partita alla posizione iniziale, annullando tutte le mosse (chiede conferma)." disabled={!game.canUndo||busy||!!jobId||browsingHistory} onClick={()=>void undo(true)}><span aria-hidden="true">⟲</span> Ricomincia partita</button></>}{!game.result&&!seriousRunning&&<button disabled={!canMove||!!moveHint.suggestion?.loading} onClick={()=>void moveHint.request()} title="Prima scelta di Stockfish (blu) e di Maia (rosso) nella posizione attuale"><span aria-hidden="true">💡</span> Suggerisci mossa</button>}{game.source==='maia'&&!game.result&&!seriousRunning&&<StuckButton game={game} ply={game.version} origin="live" disabled={!canMove} onGuide={setGuided} onMarked={setNotice}/>}{(game.source==='maia'||game.source==='stockfish')&&!game.result&&<button className="danger" disabled={busy||!!jobId} onClick={resign}><span aria-hidden="true">⚑</span> Abbandona partita</button>}</div>}
          {tab==='play'&&game&&!seriousRunning&&<SuggestionBox suggestion={moveHint.suggestion} elo={game.elo}/>}
          {browsingHistory&&<div className="play-history-notice"><span>Posizione precedente · {playPly} / {game!.moves.length}</span><span className="play-history-actions">{!seriousRunning&&playFromButton(game!,playPly)}<button className="primary" onClick={()=>setPlayPosition(null)}>Torna alla posizione corrente</button></span></div>}
          {tab==='review'&&game&&<div className="review-controls board-toolbar"><button aria-label="Posizione iniziale" onClick={()=>setCursor(0)} disabled={cursor===0}>⏮</button><button aria-label="Mossa precedente" onClick={()=>setCursor(c=>Math.max(0,c-1))} disabled={cursor===0}>◀</button><span className="review-step" title="La scacchiera mostra la posizione prima della mossa indicata">{reviewMove??'Fine'}{game.version>0&&<small>mossa {moveNumber(game,Math.min(cursor,game.version-1))} / {moveNumber(game,game.version-1)}</small>}</span><button aria-label="Mossa successiva" onClick={()=>setCursor(c=>Math.min(game.version,c+1))} disabled={cursor===game.version}>▶</button><button aria-label="Ultima posizione" onClick={()=>setCursor(game.version)} disabled={cursor===game.version}>⏭</button>{playFromButton(game,cursor)}<StuckButton key={game.id+':'+cursor} game={game} ply={cursor} origin="retrospective" disabled={busy||reviewBoard.isGameOver()||reviewBoard.turn()!==game.playerColor} onGuide={id=>{setAlternativeEpisode(id);setTab('alternative')}} onMarked={setNotice}/></div>}
          {tab==='review'&&game&&<div className="analysis-arrow-controls" role="group" aria-label="Frecce di analisi">{([['stockfish','Stockfish · blu'],['maia','Maia · rosso'],['played','Giocata · bianco']] as const).map(([source,label])=><label key={source}><input type="checkbox" checked={arrowSources[source]} onChange={e=>setArrowSources(current=>({...current,[source]:e.target.checked}))}/><span className={'arrow-swatch source-'+source}/>{label}</label>)}<label title="Clicca un pezzo del giocatore che muove: su ogni casa la probabilità che Maia, al livello scelto, giochi quella mossa, colorata secondo Stockfish (verde la migliore, arancio imprecisione, rosso errore)"><input type="checkbox" checked={pieceOdds} onChange={e=>setPieceOdds(e.target.checked)}/>Mosse del pezzo</label>{pieceVerdicts.error&&<span role="alert">{pieceVerdicts.error}</span>}</div>}
          {tab==='train'&&attempt?.success&&!practicing&&<div className="panel" aria-label="Confronto del puzzle">
            <p>{puzzleComparison.visible?'Confronto dalla posizione iniziale del puzzle.':'La scacchiera mostra la tua soluzione.'}</p>
            <div className="analysis-arrow-controls"><span><i className="arrow-swatch source-solution"/> La tua soluzione · verde{attempt?.actual&&exercise&&<> · Stockfish {objectiveScore(attempt.actual,exercise.turn)}</>}</span><span><i className="arrow-swatch source-played"/> Giocata in partita · bianco{puzzleComparison.data?.playedScore&&exercise&&<> · Stockfish {objectiveScore(puzzleComparison.data.playedScore,exercise.turn)}</>}</span>{attempt?.best?.pv[0]&&attempt.best.pv[0]!==puzzleSolution&&exercise&&<span>Migliore per Stockfish: {attempt.best.san[0]} · {objectiveScore(attempt.best,exercise.turn)}</span>}{puzzleComparison.data?.maia&&puzzleComparison.data.maia===puzzleSolution
              ?<span>Maia {puzzleComparison.data.elo??''} avrebbe giocato la stessa mossa</span>
              :<span><i className="arrow-swatch source-maia"/> Maia {puzzleComparison.data?.elo??''} · rosso</span>}</div>
            {puzzleComparison.data?.loading&&<p role="status">Calcolo della prima scelta di Maia…</p>}
            {puzzleComparison.data?.error&&<p role="status">{puzzleComparison.data.error} <button onClick={puzzleComparison.retry}>Riprova confronto</button></p>}
            {puzzleComparison.data?.played&&<button onClick={puzzleComparison.toggle}>{puzzleComparison.visible?'Mostra la tua soluzione':'Mostra confronto con frecce'}</button>}
            <p className="footnote">La freccia rossa indica la mossa più probabile al livello della partita, non necessariamente la migliore.</p>
          </div>}
          {((tab==='play'||tab==='review')&&game&&!seriousRunning||tab==='train'&&exercise)&&<LichessAnalysis key={tab==='train'?exercise!.id:game!.id+':'+tab} fen={boardFen} orientation={orientation} game={tab==='train'?undefined:game} ply={tab==='review'?cursor:playPly}/>}
        </section>
        <aside className="coach-column">
          {tab==='train'&&exercise&&<PuzzleFeedback fen={exercise.fen} onPlayAfter={playAfterPuzzle(exercise)} onPlayFrom={{label:`Gioca da qui col ${exercise.turn==='w'?'Bianco':'Nero'}`,play:()=>void playFromFen(exercise.fen,exercise.turn,elo,fromTitle('Puzzle dalla partita',exercise.gameNumber,exercise.gameTitle??exercise.theme,Number(exercise.fen.split(' ')[5]??1),exercise.turn))}} canRestart={dueExercises.length>0} comparing={puzzleComparing} practice={practicing?practice!.result:undefined} onPractice={()=>{puzzleMotion.show(null);setPractice({session:session!.id,result:null})}} motionMessage={puzzleMotion.message} attempt={attempt} busy={busy} ready={!!session} hasNext={!!nextPuzzle} onNext={()=>{if(nextPuzzle)void pickExercise(nextPuzzle)}} onRestart={()=>{setCompletedPuzzles([]);if(dueExercises[0])void pickExercise(dueExercises[0])}}/>}
          {tab==='play'&&jobId&&<section className="panel" role="status"><p>Analisi automatica della partita… {progress}%</p><progress value={progress} max={100}/></section>}
          {tab==='review'&&<>
            <div className="review-toolbar"><div className="row"><button className="primary" onClick={analyze} disabled={!game?.version||busy||!!jobId}>{game?.analysis?'Ricalcola analisi':'Analizza partita'}</button>{(game?.source==='maia'||game?.source==='stockfish')&&!game.result&&<button disabled={!!jobId} onClick={()=>setTab('play')}>Continua partita</button>}</div>{jobId&&<div role="status"><p>Stockfish analizza la partita… {progress}%</p><progress value={progress} max={100}/></div>}</div>
            {game&&<ReviewSummary game={game} cursor={cursor} onPosition={setCursor}/>}
            {game&&<PgnExport game={game}/>}
            <PanelTabs id="review" label="Pannelli della revisione" value={reviewTab} onChange={v=>{setReviewReturn(null);setReviewTab(v)}} items={[{id:'quality',label:'Decisioni'},{id:'moves',label:'Mosse'},{id:'evaluation',label:'Andamento'},{id:'final',label:'Commento finale'},{id:'tutor',label:'Tutor'},{id:'insights',label:'Approfondimenti'}]}/>
          </>}
          {tab==='review'&&<div role="tabpanel" id="review-panel-final" aria-labelledby="review-tab-final" hidden={reviewTab!=='final'}>{game?<FinalReview game={game} disabled={!!jobId||busy} onPosition={ply=>{setCursor(ply);setReviewReturn({tab:'final',ply});setReviewTab('moves')}}/>:<section className="panel"><p>Seleziona una partita per richiedere il commento finale.</p></section>}</div>}
          {tab==='review'&&<div role="tabpanel" id="review-panel-evaluation" aria-labelledby="review-tab-evaluation" hidden={reviewTab!=='evaluation'}>{game?<EvaluationChart game={game} cursor={cursor} onPosition={setCursor} analyzing={!!jobId} onAnalyze={analyze}/>:<section className="panel"><p>Seleziona una partita per visualizzare il grafico.</p></section>}</div>}
          {tab==='review'&&<div role="tabpanel" id="review-panel-moves" aria-labelledby="review-tab-moves" hidden={reviewTab!=='moves'}>{reviewReturn&&<button className="full review-return" onClick={backToList}>← Torna {reviewReturn.tab==='quality'?'alle decisioni':'al commento finale'}</button>}{game?<MoveReview game={game} cursor={cursor} onPosition={setCursor} level={reviewElo} onLevel={setReviewElo} prediction={visiblePrediction} error={predictionError} onRetry={()=>setRetry(n=>n+1)} analyzing={busy||!!jobId} onAnalyze={analyze}/>:<section className="panel"><p>Gioca una partita o importa un PGN per iniziare.</p></section>}</div>}
          {game&&(tab==='review'||(tab==='play'&&!!game.result))&&<div role={tab==='review'?'tabpanel':undefined} id="review-panel-quality" aria-labelledby={tab==='review'?'review-tab-quality':undefined} hidden={tab==='review'&&reviewTab!=='quality'}><DecisionQuality game={game} disabled={!!jobId||busy} onAnalyze={analyze} onPosition={ply=>{setTab('review');setCursor(ply);setReviewReturn({tab:'quality',ply});setReviewTab('moves')}}/><button className="full" onClick={()=>{setTab('review');setReviewTab('final')}}>Commento finale · andamento e punti da approfondire →</button>{game.analysis&&game.source!=='stockfish'&&<button className="full" onClick={()=>{setStudyGame(game.id);showStudySection('pack');navigate('study')}}>Studia questa partita · quiz, flashcard, tutor →</button>}<details className="panel maia-secondary"><summary>Somiglianza con Maia · facoltativa</summary><RatingPanel key={'rating:'+game.id+':'+game.version+':'+game.revision} game={game} disabled={!!jobId||busy} onRated={rating=>setGame(current=>current?.id===game.id&&current.version===game.version&&current.revision===game.revision?{...current,rating}:current)}/></details></div>}
          {tab==='review'&&!game&&<div role="tabpanel" id="review-panel-quality" aria-labelledby="review-tab-quality" hidden={reviewTab!=='quality'} className="panel">Seleziona una partita per rivedere la qualità delle decisioni.</div>}
          {tab==='play'&&<>
            {game?.source==='stockfish'&&<section className="panel refutation-panel" aria-label="Confutazione"><span className="eyebrow">IMPARA DAL TENTATIVO</span><h3>Difendi {refutationOrigin?.gameId===game.id?refutationOrigin.san:'la tua mossa'} contro Stockfish</h3><p className="muted">La partita parte dopo la mossa che l’esercizio ha rifiutato. Stockfish gioca a piena forza: la sua prima risposta è di solito ciò che non avevi visto. Annulla e prova altre difese per capire se il problema si può riparare.</p><small className="footnote">Partita di studio: non crea puzzle e non entra nei Progressi.</small>{refutationOrigin?.gameId===game.id&&<button className="full" disabled={busy} onClick={()=>{const origin=refutationOrigin;if(origin.kind==='study')navigate('study');else if(origin.kind==='puzzle'&&exercise?.id===origin.targetId)setTab('train');else void openTraining(origin.kind,origin.targetId)}}>← Torna {refutationOrigin.kind==='puzzle'?'al puzzle':refutationOrigin.kind==='study'?'allo studio':'all’esercizio'}</button>}</section>}
            {serious&&(seriousMode||game?.serious)&&!seriousRunning&&(serious.last?.state==='cause'||game?.id===serious.last?.id)&&<SeriousCorrection data={serious} onData={setSerious} onBoard={!!mistake} onReview={(id,ply)=>void openGame(id,ply)}/>}
            {game&&<MoveHistory key={game.id} game={game} ply={playPly} onPosition={showPlayPosition} onReview={analyze} reviewDisabled={seriousRunning||!game.version||busy||botThinking||!!jobId}/>}
            <section className="panel play-setup" tabIndex={-1} aria-label="Nuova partita"><span className="eyebrow">IL TUO SPARRING PARTNER</span><h2>{game?'Nuova partita':engine==='experimental'?'Gioca contro lo Sperimentale':'Gioca contro Maia'}</h2><p className="muted">Mosse e imperfezioni ispirate al gioco umano.</p>
              <div className="segmented" role="group" aria-label="Tipo di partita">{([[false,'Libera'],[true,'Seria']] as const).map(([value,label])=><button key={label} aria-pressed={seriousMode===value} disabled={busy} onClick={()=>setSeriousMode(value)}>{label}</button>)}</div>
              {seriousMode?<SeriousSetup data={serious} level={seriousLevel} onLevel={setSeriousPick} current={game?.id} disabled={busy||!!jobId} onResume={id=>void openGame(id)}/>:<>
              <p className="next-opponent" aria-live="polite">Prossima partita: <strong>{engine==='experimental'?'Sperimentale':'Maia'}</strong> · livello {elo}. La scelta si applica premendo «{game?'Nuova partita':'Inizia partita'}».</p>
              {game?.source==='maia'&&!game.serious&&!game.result&&(game.engine??'maia')===engine&&game.elo!==elo&&<div className="level-change" role="status"><span>La partita in corso è a livello {game.elo}.</span><button disabled={busy} onClick={()=>void applyLevel()}>Applica {elo} a questa partita</button></div>}
              {game?.source==='maia'&&(game.engine??'maia')!==engine&&<p className="engine-change-notice" role="status">La partita sulla scacchiera resta contro {game.engineLabel??'Maia'}. Per usare {engine==='experimental'?'lo Sperimentale':'Maia'}, avvia una nuova partita.</p>}
              {game?.engine==='experimental'&&engine==='experimental'&&opponents.status?.available&&game.engineVersion!==opponents.status.version&&<p className="engine-change-notice" role="status">Il servizio usa una versione diversa da questa partita. Avvia una nuova partita per provare il modello disponibile.</p>}
              <OpponentChoice engine={engine} onEngine={choose=>{setEngine(choose);if(choose==='experimental'){const [low,high]=experimentalRange(opponents.status);setElo(e=>Math.min(high,Math.max(low,e)))}}} status={opponents.status} checking={opponents.checking} onRefresh={opponents.refresh} disabled={busy}/>
              <div className="field-label">Livello di riferimento <strong>{elo}</strong></div>
              <div className="chip-row" role="group" aria-label="Livelli consigliati">{levels.map(level=><button key={level} className="chip" aria-pressed={elo===level} disabled={level<eloRange[0]||level>eloRange[1]} onClick={()=>setElo(level)}>{level}</button>)}</div>
              <input className="level-range" aria-label={engine==='experimental'?'Livello Sperimentale':'Livello Maia'} type="range" min={eloRange[0]} max={eloRange[1]} step="100" value={elo} onChange={e=>setElo(Number(e.target.value))}/><div className="range-labels"><span>{eloRange[0]}</span><span>{eloRange[1]}</span></div>
              {engine==='maia'&&<><div className="field-label">Scelta delle mosse di Maia</div>
              <div className="segmented selection-choice" role="group" aria-label="Scelta delle mosse di Maia">{(Object.entries(SELECTIONS) as [Selection,typeof SELECTIONS[Selection]][]).map(([value,option])=><button key={value} aria-pressed={selection===value} disabled={busy} onClick={()=>setSelection(value)}>{option.label}</button>)}</div>
              <small className="footnote">{selectionHelp[selection]}</small></>}</>}
              <div className="field-label">Il tuo colore</div>
              <div className="segmented color-choice" role="group" aria-label="Il tuo colore">{([['w','♔','Bianco'],['b','♚','Nero'],['random','⚄','Casuale']] as const).map(([value,icon,label])=><button key={value} aria-pressed={color===value} onClick={()=>setColor(value)}><span aria-hidden="true">{icon}</span>{label}</button>)}</div>
              <button className="primary full big" onClick={()=>void startGame()} disabled={busy||!!jobId||botThinking||cannotStart}>{seriousMode?'Inizia partita seria':game?'Nuova partita':'Inizia partita'} →</button>
              <small className="footnote">Il livello guida il modello; non equivale a un rating agonistico certificato.</small>
              {!game&&<p className="tutor-tip"><strong>Il tutor osserva.</strong> Alla fine rivedremo le decisioni più interessanti e creeremo esercizi dalle tue posizioni.</p>}
              <div className="engine-status"><span className={(!seriousMode&&engine==='experimental'?opponents.status?.available:maiaStatus==='Maia pronto')?'status-dot':'status-dot waiting'}/>{!seriousMode&&engine==='experimental'?(opponents.status?.available?'Sperimentale disponibile':'Sperimentale non disponibile'):maiaStatus}<small>{stockfish}</small></div>
            </section>
            {game&&<PgnExport game={game}/>}
          </>}
          {tab==='review'&&<><div role="tabpanel" id="review-panel-tutor" aria-labelledby="review-tab-tutor" hidden={reviewTab!=='tutor'}>{game?<TutorPanel key={game.id+':'+game.version+':'+game.analysis?.createdAt} game={game} disabled={!!jobId||!game.analysis} onPosition={setCursor} onPuzzle={id=>{const ex=exercises.find(e=>e.id===id);if(ex)pickExercise(ex);else fail(new Error('Esercizio non disponibile: ricarica la pagina.'))}} onDrill={id=>{setRequestedDrill(id);setTab('drill')}}/>:<section className="panel"><p>Seleziona una partita per consultare il tutor.</p></section>}</div><div role="tabpanel" id="review-panel-insights" aria-labelledby="review-tab-insights" hidden={reviewTab!=='insights'} className="insights-grid">
            <section className="panel"><span className="eyebrow">MOMENTI DA RIVEDERE</span><h2>Le mosse più costose</h2>{jobId?<div role="status"><p>Stockfish analizza la partita… {progress}%</p><progress value={progress} max={100}/></div>:!game?<p className="empty-text">Gioca una partita o importa un PGN per iniziare.</p>:<>{!game.analysis?<p className="muted">Avvia la revisione per individuare le decisioni da allenare.</p>:game.analysis.critical.length?game.analysis.critical.map(d=><button className={`moment ${cursor===d.ply?'chosen':''}`} key={d.ply} onClick={()=>setCursor(d.ply)}><span>{Math.floor(d.ply/2)+1}{d.ply%2?'…':'.'} {d.playedSan}</span><span>{d.label}</span><small>{d.insight?.label||d.theme}</small></button>):<p className="muted">Nessun errore rilevante individuato nel budget di analisi. Non significa gioco perfetto.</p>}</>}{decision&&<div className="decision"><h3>Hai giocato {decision.playedSan}</h3><p>Alternativa: <strong>{decision.best.san[0]||'—'}</strong></p><p className="variation">{decision.best.san.join(' ')}</p><small>Valutazione dal lato che muove: {score(decision.actual)} → {score(decision.best)}. Profondità {decision.best.depth}.</small><ChessInsights insight={decision.insight} compact/></div>}</section>
            <section className="panel"><span className="eyebrow">MAIA</span><h3>Mosse più probabili a questo livello</h3>{visiblePrediction?.moves.slice(0,3).map(m=><div className="policy" key={m.uci}><strong>{m.san}</strong><div><span style={{width:`${m.probability*100}%`}}/></div><span>{Math.round(m.probability*100)}%</span></div>)}{!visiblePrediction&&<p className="muted">{game?'Caricamento delle previsioni…':'Nessuna posizione selezionata.'}</p>}<small className="footnote">Probabilità del modello, non giudizi sulla qualità delle mosse.</small></section>
            </div>
          </>}
          {tab==='train'&&<section className="panel puzzle-panel"><span className="eyebrow">DALLE TUE PARTITE{exercise?.code&&<> · <span className="puzzle-code" title="Codice del puzzle: partita, mossa e colore che muove">PUZZLE #{exercise.code}</span></>}</span><h2>{exercise?exercise.theme:'Il tuo primo esercizio'}</h2>{!!exercise?.repeats&&<p className="puzzle-repeat" title="Stessa posizione, ritrovata in un'altra partita con lo stesso errore: il puzzle torna in scadenza invece di essere duplicato">↻ Errore ripetuto in {exercise.repeats+1} partite</p>}{!exercise?<p className="empty-text">Gli esercizi nasceranno dalla revisione delle tue partite. Gioca o importa un PGN, poi avvia l'analisi.</p>:<><p className="muted">{attempt?.closed?'Confronta la posizione sulla scacchiera con la variante di riferimento.':'Muovi sulla scacchiera. Sono accettate anche alternative che mantengono la qualità della posizione.'}</p>{!attempt?.closed&&session&&<div className="row"><button disabled={busy||hintsDone} title={hintsDone?'Hai visto tutti gli indizi: prova una mossa o chiedi la soluzione':undefined} onClick={()=>puzzleHelp()}><span aria-hidden="true">💡</span> {hints.length?'Un altro indizio':'Chiedi un indizio'}</button><button disabled={busy} onClick={()=>void puzzleHelp(true)}>Mostra soluzione</button></div>}{autoHint&&!attempt?.closed&&<p className="puzzle-auto-hint" role="note">Secondo tentativo sbagliato: invece di provare a caso, parti dall’indizio qui sotto. Ti dice che cosa cercare.</p>}{!!hints.length&&<ol className="puzzle-hints" aria-label="Indizi">{hints.map(h=><li key={h.level} className="hint"><strong>{h.title}</strong> {h.themes?h.themes.map(themeLabel).join(', '):h.text}{h.line&&h.fen&&<> <ShowLine fen={h.fen} line={h.line} title={h.title}/></>}</li>)}</ol>}{attempt?.closed&&<div className="puzzle-solution"><h3>Variante di riferimento</h3><p className="variation">{attempt.best?.san.join(' ')}{!!attempt.best?.pv.length&&<> <ShowLine fen={exercise.fen} line={attempt.best.pv} title="Variante di riferimento"/></>}</p>{attempt.solution&&<SolutionNote solution={attempt.solution} color={exercise.turn}/>}<small>{attempt.assisted?'Esercizio con aiuto.':'Esercizio senza aiuti.'} Ripasso: {new Date(attempt.dueAt).toLocaleDateString('it-IT')}.</small>
            {noting===exercise.id+(session?.id??'')?<NoteForm initial={{example:exercise.code?`Puzzle #${exercise.code}: `:'',fen:exercise.fen,exerciseId:exercise.id}} onSaved={()=>{setNoting(null);setNotice('Nota salvata nel Taccuino (Studio → Taccuino).')}} onCancel={()=>setNoting(null)}/>
              :<button className="quiet" onClick={()=>setNoting(exercise.id+(session?.id??''))}>✎ Annota nel taccuino</button>}</div>}</>}</section>}
          {tab==='train'&&exercise&&<StubbornPuzzle exerciseId={exercise.id} sessionId={session?.id} version={session?.version??0} closed={!!attempt?.closed}/>}
          {tab==='train'&&exercise&&<ExerciseSource title={exercise.gameTitle} number={exercise.gameNumber} createdAt={exercise.gameCreatedAt} fen={exercise.fen} disabled={busy} onReview={()=>void openGame(exercise.gameId,exercise.ply)}/>}
          {tab==='train'&&<PuzzleCode disabled={busy} onOpen={ex=>void pickExercise(ex)}/>}
          {tab==='train'&&allDue.length>0&&<details className="due-list"><summary><span className="due-list-link">Da ripassare</span><span className="count-chip">{filtering?`${dueExercises.length} di ${allDue.length}`:profile?.due??dueExercises.length}</span></summary><div className="row puzzle-filters" role="group" aria-label="Filtra i puzzle"><label>Fase <select aria-label="Fase del puzzle" value={puzzleFilter.phase} onChange={e=>setPuzzleFilter(f=>({...f,phase:e.target.value}))}><option value="">Tutte</option>{(Object.entries(PHASE_LABELS) as [PuzzlePhase,string][]).map(([id,label])=><option key={id} value={id}>{label} ({allDue.filter(ex=>ex.phase===id).length})</option>)}</select></label><label>Tema <select aria-label="Tema del puzzle" value={puzzleFilter.theme} onChange={e=>setPuzzleFilter(f=>({...f,theme:e.target.value}))}><option value="">Tutti</option>{[...new Set(allDue.map(ex=>ex.theme))].sort().map(t=><option key={t} value={t}>{t} ({allDue.filter(ex=>ex.theme===t).length})</option>)}</select></label></div>{!dueExercises.length&&<p className="empty-text">Nessun puzzle da ripassare con questi filtri.</p>}<div className="exercise-list">{dueExercises.map(ex=><button key={ex.id} className={exercise?.id===ex.id?'exercise-link chosen':'exercise-link'} disabled={busy} onClick={()=>pickExercise(ex)}><span>{ex.theme}</span><small>{ex.code&&<>#{ex.code} · </>}{ex.phase&&<>{PHASE_LABELS[ex.phase]} · </>}Mossa {ex.fen.split(' ')[5]} · {new Date(ex.dueAt).getTime()<=Date.now()?'da ripassare':'programmato'}</small></button>)}</div><InfoNote summary="Quando un puzzle esce dalla lista">Escono dalla lista solo i puzzle risolti al primo tentativo senza aiuti; torneranno alla scadenza del ripasso. Dopo 3 soluzioni indipendenti di fila un puzzle è imparato ed esce dalla rotazione. Se ripeti lo stesso errore in un'altra partita non nasce un puzzle nuovo: quello esistente torna subito da ripassare. I puzzle nascono solo dagli errori da 1,80 in su (e dai matti mancati) e quelli nuovi entrano nella lista pochi al giorno, i più gravi per primi: quanti, lo decide il limite delle nuove posizioni in «Organizza la settimana». La fase è il finale quando restano al massimo 4 pezzi oltre a re e pedoni, l’apertura fino alla mossa 12, altrimenti il mediogioco.</InfoNote>{!!profile?.newWaiting&&<p className="footnote">{profile.newWaiting} puzzle nuovi in attesa: entrano nella lista nei prossimi giorni.</p>}{!!profile?.reviewsPostponed&&<p className="footnote puzzle-postponed">{profile.reviewsPostponed} puzzle da ripassare rimandati: ne vedi al massimo 15 al giorno, prima quelli che non vedi da più tempo.</p>}</details>}
          {tab==='train'&&exercise&&<MistakeHistory key={exercise.id} kind="puzzle" targetId={exercise.id} revision={session?.version??0} onPlay={m=>void playMistake('puzzle',exercise.id,m)}/>}
          {tab==='train'&&attempt?.closed&&attempt.insight&&<section className="panel"><ChessInsights insight={attempt.insight} compact/></section>}
        </aside>
      </div></>}
      {tab==='archive'&&<GameArchive games={saved} disabled={!!jobId||busy} onOpen={id=>void openGame(id)}/>}
      <footer>SparringMate · Prototipo locale <span>Maia per il gioco umano. Stockfish per la verifica.</span></footer>
    </main>
  </div>
}
