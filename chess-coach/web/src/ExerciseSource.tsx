// code: the visible name of the exercise ('BLUNDER #88-15B'), to point at one position when reporting it.
export default function ExerciseSource({title,number,createdAt,fen,onReview,disabled=false,code}:{title?:string;number?:number|null;createdAt?:string;fen:string;onReview:()=>void;disabled?:boolean;code?:string|null}){
  const fields=fen.split(' ')
  const date=createdAt?new Date(createdAt):null
  return <section className="panel exercise-source" aria-label="Partita di origine">
    <span className="eyebrow">DALLA TUA PARTITA{number!=null&&<> #{number}</>}{code&&<> · <span className="puzzle-code" title="Codice della posizione: partita, mossa e colore che muove">{code}</span></>}</span>
    <h3>{title||'Partita salvata'}</h3>
    <p className="footnote">{date&&!Number.isNaN(date.getTime())&&<>{date.toLocaleString('it-IT',{dateStyle:'short',timeStyle:'short'})} · </>}Mossa {fields[5]}{fields[1]==='b'?'…':'.'} · {fields[1]==='b'?'Nero':'Bianco'}</p>
    <button onClick={onReview} disabled={disabled}>Rivedi questa mossa nella partita</button>
  </section>
}
