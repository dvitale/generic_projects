import {test,expect} from '@playwright/test'

test.beforeEach(async({page})=>{
  await page.route('**/api/maia/predict',route=>{
    const positions=route.request().postDataJSON().positions
    return route.fulfill({json:{predictions:positions.map(()=>({moves:[{uci:'g6g7',san:'Qg7#',probability:.9}],whiteExpectedScore:.9,whiteOutcome:{win:.9,draw:0,loss:.1}}))}})
  })
})
test.afterEach(async({page})=>{await page.unrouteAll({behavior:'ignoreErrors'})})

test('a puzzle opened by its code explains why it keeps failing, briefly while open and fully once closed',async({page,request})=>{
  const pgn='[FEN "6k1/8/5KQ1/8/8/8/6P1/8 b - - 0 1"]\n[SetUp "1"]\n\n1... Kh8 2. Qg8+ *'
  const game=await(await request.post('/api/import',{data:{pgn,color:'w'}})).json()
  const job=await(await request.post(`/api/games/${game.id}/analysis`,{data:{}})).json()
  await expect.poll(async()=>(await(await request.get('/api/jobs/'+job.jobId)).json()).status,{timeout:30000}).toBe('complete')
  const {number}=await(await request.get(`/api/games/${game.id}`)).json()
  const ex=await(await request.get(`/api/exercises/code/${encodeURIComponent(`#${number}-2B`)}`)).json()
  // An earlier session with three wrong tries makes the puzzle stubborn.
  const s=(await(await request.post(`/api/exercises/${ex.id}/sessions`,{data:{}})).json()).id
  for(const [version,move] of ['g6g8','g6h7','g6e8'].entries())
    await request.post(`/api/exercises/${ex.id}/attempts`,{data:{session_id:s,move,version}})
  await request.post(`/api/exercises/${ex.id}/reveal`,{data:{session_id:s}})
  await page.goto('/')
  await page.getByRole('button',{name:/^Puzzle/}).click()
  await page.getByLabel('Codice del puzzle').fill(`PUZZLE #${number}-2b`)
  await page.getByRole('button',{name:'Apri',exact:true}).click()
  await expect(page.locator('.puzzle-panel .puzzle-code')).toHaveText(`PUZZLE #${number}-2B`)
  const panel=page.getByRole('region',{name:'Perché questo puzzle ti blocca'})
  // Nothing before the first try of the session: the first answer stays independent.
  await expect(panel).toHaveCount(0)
  await page.locator('[data-square="g6"]').click();await page.locator('[data-square="g8"]').click()
  await expect(panel).toBeVisible({timeout:30000})
  await expect(panel).toContainText('Qg8+')
  await expect(panel).toContainText('perde la donna in g8')
  // The refutation replayed in a window gives the score at its start and at its end.
  await panel.getByRole('button',{name:'Mostra'}).first().click()
  const scores=page.getByLabel('Punteggio della variante')
  await expect(scores).toContainText(/Punteggio all’inizio matto del Bianco in 1 → a fine sequenza (patta|[+−]\d)/,{timeout:30000})
  await page.keyboard.press('Escape')
  await expect(panel).toContainText('A puzzle chiuso qui trovi anche')
  await page.getByRole('button',{name:'Mostra soluzione',exact:true}).click()
  await page.getByRole('button',{name:'Salta: mostra subito'}).click()
  await expect(panel).toContainText('Questo puzzle torna dopo 1, 3 e 7 giorni',{timeout:30000})
  // A wrong code says so.
  await page.getByLabel('Codice del puzzle').fill('#999-1B')
  await page.getByRole('button',{name:'Apri',exact:true}).click()
  await expect(page.getByRole('alert').filter({hasText:'Nessun puzzle con codice #999-1B'})).toBeVisible()
})
