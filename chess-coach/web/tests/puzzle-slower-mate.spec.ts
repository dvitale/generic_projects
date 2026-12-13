import {test,expect} from '@playwright/test'

test.beforeEach(async({page})=>{
  await page.route('**/api/maia/predict',route=>{
    const positions=route.request().postDataJSON().positions
    return route.fulfill({json:{predictions:positions.map(()=>({moves:[{uci:'h6h7',san:'h7',probability:.9}],whiteExpectedScore:.9,whiteOutcome:{win:.9,draw:0,loss:.1}}))}})
  })
})
test.afterEach(async({page})=>{await page.unrouteAll({behavior:'ignoreErrors'})})

test('a rejected move that still mates says a quicker mate exists and shows its line up to the mate',async({page,request})=>{
  // Puzzle 78-34B: 34.h7 mates in 4, 34.Qg7# at once.
  const pgn='[FEN "1rq2k2/p4p2/4R2P/8/6Q1/8/PPP2PP1/3R2K1 w - - 0 34"]\n[SetUp "1"]\n\n34. h7 *'
  const game=await(await request.post('/api/import',{data:{pgn,color:'w'}})).json()
  const job=await(await request.post(`/api/games/${game.id}/analysis`,{data:{}})).json()
  await expect.poll(async()=>(await(await request.get('/api/jobs/'+job.jobId)).json()).status,{timeout:30000}).toBe('complete')
  const exercise=(await(await request.get('/api/exercises')).json()).find((ex:{gameId:string})=>ex.gameId===game.id)
  const earlier=await(await request.post(`/api/exercises/${exercise.id}/sessions`,{data:{}})).json()
  await request.post(`/api/exercises/${exercise.id}/attempts`,{data:{session_id:earlier.id,move:'h6h7',version:0}})
  await request.post(`/api/exercises/${exercise.id}/reveal`,{data:{session_id:earlier.id}})
  await page.route('**/api/exercises',async route=>{
    const exercises=await(await route.fetch()).json()
    await route.fulfill({json:exercises.filter((ex:{gameId:string})=>ex.gameId===game.id)})
  })
  await page.goto('/')
  await page.getByRole('button',{name:/^Puzzle/}).click()
  const feedback=page.getByRole('region',{name:'Esito del puzzle'})
  await expect(feedback).toContainText('Trova una buona mossa')
  await page.locator('[data-square="h6"]').click();await page.locator('[data-square="h7"]').click()
  const note=feedback.locator('.puzzle-repeated')
  await expect(note).toContainText('Dà matto anche questa, in 4 mosse, ma qui ce n’è uno più rapido',{timeout:30000})
  await expect(note.locator('summary')).toHaveText('Il matto in 4 con h7')
  await expect(note.locator('.variation')).toContainText('Qd8#')
  await expect(note).not.toContainText('confuta')
})

test('a rejected move that stays won says a mate was missed, never that it is refuted',async({page,request})=>{
  // Puzzle 33-22B: 22.Nxe7 stays at +10, 22.Nxd6# mates at once.
  const pgn='[FEN "B2qkb2/3brp2/p2p3p/2p1pNp1/4P3/3P2BP/1PPQ1PP1/R4RK1 w - - 1 22"]\n[SetUp "1"]\n\n22. Nxe7 *'
  const game=await(await request.post('/api/import',{data:{pgn,color:'w'}})).json()
  const job=await(await request.post(`/api/games/${game.id}/analysis`,{data:{}})).json()
  await expect.poll(async()=>(await(await request.get('/api/jobs/'+job.jobId)).json()).status,{timeout:30000}).toBe('complete')
  const exercise=(await(await request.get('/api/exercises')).json()).find((ex:{gameId:string})=>ex.gameId===game.id)
  const earlier=await(await request.post(`/api/exercises/${exercise.id}/sessions`,{data:{}})).json()
  // Three wrong tries make the puzzle stubborn: Nxe7 and Nxh6 stay won, Ng7+ drops the knight.
  for(const [version,move] of ['f5e7','f5h6','f5g7'].entries())
    await request.post(`/api/exercises/${exercise.id}/attempts`,{data:{session_id:earlier.id,move,version}})
  await request.post(`/api/exercises/${exercise.id}/reveal`,{data:{session_id:earlier.id}})
  await page.route('**/api/exercises',async route=>{
    const exercises=await(await route.fetch()).json()
    await route.fulfill({json:exercises.filter((ex:{gameId:string})=>ex.gameId===game.id)})
  })
  await page.goto('/')
  await page.getByRole('button',{name:/^Puzzle/}).click()
  const feedback=page.getByRole('region',{name:'Esito del puzzle'})
  await expect(feedback).toContainText('Trova una buona mossa')
  await page.locator('[data-square="f5"]').click();await page.locator('[data-square="e7"]').click()
  const note=feedback.locator('.puzzle-repeated')
  await expect(note).toContainText('Vince anche questa, ma qui c’è un matto in 1',{timeout:30000})
  await expect(note.locator('summary')).toHaveText('Come continua Nxe7')
  await expect(feedback).not.toContainText('confuta')
  // The stubborn panel groups the won moves apart and asks for the mate, not for a defence against a reply.
  const panel=page.getByRole('region',{name:'Perché questo puzzle ti blocca'})
  await expect(panel).toContainText('lasciano sfuggire il matto',{timeout:30000})
  await expect(panel).toContainText('perde il cavallo in g7')
  await expect(panel.locator('.footnote')).toContainText('Le mosse più provate vincono comunque, ma qui c’è un matto. Cercalo')
  await expect(panel.locator('.footnote')).not.toContainText('più rapido')
})
