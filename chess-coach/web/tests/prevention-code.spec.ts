import {test,expect} from '@playwright/test'

const FEN='r2q1rk1/1p2npp1/p1b1p2p/4P3/1PPb4/N2p1N1P/P4PP1/1RBQR1K1 w - - 1 15'
const position={id:'code-a',gameId:'g',title:'Allenamento con Maia 600',code:'88-15B',gameNumber:88,ply:28,fen:FEN,turn:'w',moveNumber:15,legalMoves:['d1d3','f3d4'],dueAt:'2026-11-01T00:00:00Z',streak:0}
const other={...position,id:'code-b',code:'90-20N',gameNumber:90,fen:'r6k/8/5KQ1/8/8/8/8/8 w - - 0 20',moveNumber:20,legalMoves:['g6g7']}

test('a Blunder prevention position shows its code, opens from it and the explanation shows the position it talks about',async({page})=>{
  const opened:string[]=[]
  await page.route('**/api/prevention',route=>route.fulfill({json:{positions:[position],stats:{firstAttempts:0,firstSuccesses:0},reach:{lapse:1,typical:0,complex:0,pending:0,available:true,description:'Test'},rule:{description:'Test'}}}))
  await page.route('**/api/prevention/*/sessions',route=>{opened.push(route.request().url());return route.fulfill({json:{id:'s',version:1,exposure:'new'}})})
  await page.route('**/api/prevention/code/*',route=>route.request().url().endsWith('%2390-20n')?route.fulfill({json:other}):route.fulfill({status:404,json:{detail:'Nessuna posizione di Blunder prevention con codice #1-1B.'}}))
  await page.route('**/api/training/prevention/*/mistakes',route=>route.fulfill({json:[{id:1,fen:FEN,move:'d1d3',san:'Qxd3',createdAt:'2026-10-19T09:19:16Z',lossCp:800,reference:{cp:-10,mate:null},actual:{cp:-810,mate:null,san:['Qxd3','Bxf2+']}}]}))
  await page.route('**/api/training/prevention/*/mistakes/1/explain',route=>route.fulfill({json:{explanation:{reason:'L’alfiere nero in d4 dà scacco in f2.',continuation:'…',lesson:'Controlla f2.'}}}))
  await page.goto('/');await page.getByRole('button',{name:'Blunder prevention',exact:true}).click()
  await expect(page.getByText('BLUNDER #88-15B',{exact:true})).toBeVisible()
  // The explanation names the position it talks about, which the main board may no longer show.
  await page.getByRole('button',{name:'Spiega motivo',exact:true}).click()
  const panel=page.locator('.mistake-position')
  await expect(panel).toContainText('quella in cui hai provato Qxd3')
  await expect(panel.locator('.mini-board img[src$="bb.png"]')).toHaveCount(2)
  await page.screenshot({path:'test-results/prevention-code.png',fullPage:true})
  await page.getByRole('button',{name:'Chiudi',exact:false}).first().click().catch(()=>{})
  const code=page.getByRole('textbox',{name:'Codice della posizione'})
  await code.fill('#1-1B');await page.getByRole('form',{name:'Apri una posizione dal codice'}).getByRole('button',{name:'Apri'}).click()
  await expect(page.getByRole('alert').filter({hasText:'Nessuna posizione'})).toBeVisible()
  await code.fill('#90-20n');await page.getByRole('form',{name:'Apri una posizione dal codice'}).getByRole('button',{name:'Apri'}).click()
  await expect(page.getByText('BLUNDER #90-20N',{exact:true})).toBeVisible()
  expect(opened.at(-1)).toContain('/prevention/code-b/sessions')
})
