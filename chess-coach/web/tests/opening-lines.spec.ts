import {test,expect,type Page} from '@playwright/test'
import {Chess} from 'chess.js'

async function boardMove(page:Page,move:string){
  // The board takes clicks only once the opponent's reply is shown: a click before that is ignored, as in the app.
  const from=page.locator(`[data-square="${move.slice(0,2)}"]`)
  await expect(from).toHaveClass(/can-drag/)
  const response=page.waitForResponse(r=>r.url().endsWith('/move')&&r.request().method()==='POST')
  await from.click();await page.locator(`[data-square="${move.slice(2,4)}"]`).click()
  return response
}

test('Line review rejects a move out of book, shows the theory and ends with the line and the next review',async({page})=>{
  await page.addInitScript(()=>{localStorage.removeItem('chess-coach-line');localStorage.setItem('chess-coach-lines:italiana:w',JSON.stringify(['italiana:hungarian']))})
  await page.goto('/?section=drill')
  await expect(page.getByRole('heading',{name:'Partita italiana',level:3})).toBeVisible()
  await page.getByText('Linee del ripasso (1/10)').click()
  await expect(page.getByRole('checkbox',{name:'Hungarian Defense'})).toBeChecked()
  await page.getByRole('button',{name:'Ripassa Partita italiana'}).click()
  await expect(page.getByRole('heading',{name:'RIPASSO DELLA LINEA'}).or(page.getByText('Tocca a te: gioca la mossa di teoria'))).toBeVisible()
  await boardMove(page,'d2d4')
  await expect(page.getByText('✗ d4 non è la teoria.')).toBeVisible()
  await expect(page.getByText('Qui si gioca e4',{exact:false})).toBeVisible()
  await expect(page.locator('.analysis-arrow-shape[data-from="e2"][data-to="e4"]')).toHaveCount(1)
  await expect(page.locator('[data-square="d2"] img')).toBeVisible()
  await boardMove(page,'e2e4')
  // The theory is asked for at once, while the reply is still held back: the board must not stay blocked.
  await page.getByRole('button',{name:'Mostra la mossa di teoria'}).click()
  await expect(page.getByLabel('Mosse giocate')).toHaveText('1. e4 e5')
  await expect(page.locator('[data-square="e5"] img')).toBeVisible()
  await expect(page.getByText('Tocca a te: gioca la mossa di teoria')).toBeVisible()
  await expect(page.getByText('La teoria qui:',{exact:false})).toContainText('Nf3')
  // The theory move is drawn on the board too, and the arrow goes once it is played.
  await expect(page.locator('.analysis-arrow-shape[data-from="g1"][data-to="f3"]')).toHaveCount(1)
  // Once shown, the button says why it is off instead of just greying out.
  await expect(page.getByRole('button',{name:'Mossa di teoria mostrata qui sopra: giocala sulla scacchiera'})).toBeDisabled()
  await boardMove(page,'g1f3')
  await expect(page.locator('[data-square="c6"] img')).toBeVisible()
  await expect(page.getByLabel('Mosse giocate')).toHaveText('1. e4 e5 2. Nf3 Nc6')
  await expect(page.locator('.analysis-arrow-shape')).toHaveCount(0)
  await boardMove(page,'f1c4')
  await expect(page.getByRole('heading',{name:'Linea completata, con aiuti: Hungarian Defense'})).toBeVisible()
  await expect(page.locator('.line-errors')).toContainText('1. hai giocato d4; la teoria è e4')
  await expect(page.getByText('Prossimo ripasso:',{exact:false})).toBeVisible()
  // The opponent's last book move appears after the player's own.
  await expect(page.locator('[data-square="e7"] img')).toBeVisible()
  await page.setViewportSize({width:390,height:844})
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
  await page.screenshot({path:'test-results/line-review-mobile.png',fullPage:true})
  await page.setViewportSize({width:1280,height:900})
  // The end of the line continues against Maia as a drill.
  await page.getByRole('button',{name:'Continua contro Maia da qui →'}).click()
  await expect(page.locator('.player-info strong').getByText('Partita italiana: Hungarian Defense',{exact:true})).toBeVisible()
  await expect(page.getByText(/Maia 1500 · Tocca a te/)).toBeVisible({timeout:60000})
})

test('Each opening family starts a drill against Maia from the end of the chosen line',async({page})=>{
  await page.goto('/?section=drill')
  await page.getByLabel('Linea di Difesa russa (Petroff)').selectOption('russa:damiano-qe2')
  await page.getByRole('button',{name:'Avvia Difesa russa (Petroff) contro Maia'}).click()
  await expect(page.locator('.player-info strong').getByText('Difesa russa (Petroff): Damiano Variation, 4.Qe2',{exact:true})).toBeVisible()
  await expect(page.locator('[data-square="e4"] img')).toBeVisible()
  // The line goes beyond the Lichess catalogue: the exit happened inside the preset moves.
  await expect(page.locator('.opening-status')).toContainText('già nella linea scelta')
  await page.screenshot({path:'test-results/opening-drill.png',fullPage:true})
  // The page opens again on the catalogue, Openings first, with the drill in progress to resume.
  await page.reload()
  await expect(page.getByRole('heading',{name:'Aperture'})).toBeVisible()
  await expect(page.getByRole('heading',{name:'Finali'})).toBeVisible()
  const order=await page.locator('#drills-panel-catalog h2').allTextContents()
  expect(order.indexOf('Aperture')).toBeLessThan(order.indexOf('Finali'))
  await page.getByRole('button',{name:'Riprendi il drill →'}).click()
  await expect(page.locator('.player-info strong').getByText('Difesa russa (Petroff): Damiano Variation, 4.Qe2',{exact:true})).toBeVisible()
})

test('The drill says at once when the theory ends and who left it',async({page})=>{
  await page.goto('/?section=drill')
  await page.getByLabel('Linea di Partita italiana').selectOption('italiana:giuoco-piano')
  await page.getByRole('button',{name:'Avvia Partita italiana contro Maia'}).click()
  const status=page.locator('.opening-status')
  await expect(status).toContainText('C50 Italian Game: Giuoco Piano')
  await expect(status).toContainText('In teoria')
  await expect(page.getByText(/Maia 1500 · Tocca a te/)).toBeVisible({timeout:60000})
  await page.locator('[data-square="h2"]').click();await page.locator('[data-square="h4"]').click()
  await expect(status).toContainText('Fuori teoria dopo 3… Bc5 · ne sei uscito tu')
})

test('A drill as on Maia Chess: line on the board, target, extend, end and the drill review',async({page,request})=>{
  async function decide(){
    await expect(page.getByText(/Maia 1500 · Tocca a te/)).toBeVisible({timeout:60000})
    const id=await page.evaluate(()=>localStorage.getItem('chess-coach-drill'))
    const g=await(await request.get('/api/games/'+id)).json()
    const response=page.waitForResponse(r=>r.url().endsWith('/moves')&&r.request().method()==='POST')
    // Maia samples its replies: a move that allows mate in one (or ends the game) would end the drill by chance.
    const safe=(uci:string)=>{const c=new Chess(g.fen);c.move({from:uci.slice(0,2),to:uci.slice(2,4),promotion:uci[4]})
      return !c.isGameOver()&&c.moves({verbose:true}).every(m=>{const r=new Chess(c.fen());r.move(m.san);return !r.isCheckmate()})}
    const move=g.legalMoves.find(safe)??g.legalMoves[0]
    await page.locator(`[data-square="${move.slice(0,2)}"]`).click();await page.locator(`[data-square="${move.slice(2,4)}"]`).click()
    await response
  }
  await page.goto('/?section=drill')
  await expect(page.getByLabel('Durata drill')).toHaveValue('10')
  await page.getByLabel('Durata drill').selectOption('3')
  await page.getByLabel('Linea di Partita italiana').selectOption('italiana:fried-liver')
  await page.getByRole('button',{name:'Avvia Partita italiana contro Maia'}).click()
  await expect(page.locator('.player-info strong').getByText('Partita italiana: Two Knights Defense, Fried Liver Attack',{exact:true})).toBeVisible()
  for(let i=0;i<3;i++)await decide()
  await expect(page.getByText('Traguardo raggiunto (3/3 mosse).')).toBeVisible()
  await page.getByRole('button',{name:'Prolunga il drill'}).click()
  await expect(page.getByText('3 decisioni · senza limite')).toBeVisible()
  await decide()
  await expect(page.getByText('4 decisioni · senza limite')).toBeVisible()
  await expect(page.getByText(/Maia 1500 · Tocca a te/)).toBeVisible({timeout:60000})
  await page.getByRole('button',{name:'Termina e valuta',exact:true}).click()
  await expect(page.getByText('VALUTAZIONE DEL DRILL')).toBeVisible()
  await expect(page.getByText('Andamento della valutazione')).toBeVisible({timeout:90000})
  await expect(page.getByText('Precisione',{exact:true})).toBeVisible()
  await expect(page.getByRole('heading',{name:'Decisioni critiche'})).toBeVisible()
  await expect(page.getByText(/Servono almeno 10 tue decisioni non obbligate per il confronto: qui sono 4/)).toBeVisible({timeout:30000})
  await page.getByRole('button',{name:'Inizio del drill'}).click()
  await expect(page.getByText('Fine della linea: da qui il drill.')).toBeVisible()
  await page.getByRole('button',{name:'Mossa successiva'}).click()
  await expect(page.getByText('Dopo la semimossa 1 del drill.')).toBeVisible()
  await page.screenshot({path:'test-results/drill-review.png',fullPage:true})
  await page.setViewportSize({width:390,height:844})
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
  await page.screenshot({path:'test-results/drill-review-mobile.png',fullPage:true})
  await page.setViewportSize({width:1280,height:900})
  await page.getByRole('button',{name:'Rigioca la stessa linea →'}).click()
  await expect(page.locator('.player-info strong').getByText('Partita italiana: Two Knights Defense, Fried Liver Attack',{exact:true})).toBeVisible()
  await expect(page.getByText('0 / 3 decisioni')).toBeVisible()
})

test('The Ruy Lopez family lists its lines and starts a drill after the Marshall Attack',async({page})=>{
  await page.goto('/?section=drill')
  await expect(page.getByRole('heading',{name:'Partita spagnola',level:3})).toBeVisible()
  const options=await page.getByLabel('Linea di Partita spagnola').locator('option').allTextContents()
  expect(options.some(o=>o.includes('Berlin Defense, Berlin Wall'))).toBe(true)
  await page.getByLabel('Linea di Partita spagnola').selectOption('spagnola:marshall')
  await page.getByRole('button',{name:'Avvia Partita spagnola contro Maia'}).click()
  await expect(page.locator('.player-info strong').getByText('Partita spagnola: Marshall Attack',{exact:true})).toBeVisible()
  await expect(page.locator('[data-square="d5"] img')).toBeVisible()
})

test('The Colle-Zukertort family lists its lines and starts a drill after the knight reaches e5',async({page})=>{
  await page.goto('/?section=drill')
  await expect(page.getByRole('heading',{name:'Colle-Zukertort',level:3})).toBeVisible()
  const options=await page.getByLabel('Linea di Colle-Zukertort').locator('option').allTextContents()
  expect(options.some(o=>o.includes('Colle System, Anti-Colle'))).toBe(true)
  await page.getByLabel('Linea di Colle-Zukertort').selectOption('zukertort:main-qe7')
  await page.getByRole('button',{name:'Avvia Colle-Zukertort contro Maia'}).click()
  await expect(page.locator('.player-info strong').getByText('Colle-Zukertort: Colle-Zukertort, 8...Qe7 9.Ne5',{exact:true})).toBeVisible()
  await expect(page.locator('[data-square="e5"] img')).toBeVisible()
})

test('A Colle-Zukertort drill shows the plan of the opening and the idea of the line',async({page})=>{
  await page.goto('/?section=drill')
  await page.getByLabel('Linea di Colle-Zukertort').selectOption('zukertort:main-b6')
  await page.getByRole('button',{name:'Avvia Colle-Zukertort contro Maia'}).click()
  const plan=page.locator('.coach-column .line-plan')
  await expect(plan.getByText('Idee della linea')).toBeVisible()
  await expect(plan.getByText(/Con 10\.f4 il cavallo e5 è sostenuto/)).toBeVisible()
  await expect(plan.getByText(/^Piano del Bianco: Ce5/)).toBeVisible()
})
