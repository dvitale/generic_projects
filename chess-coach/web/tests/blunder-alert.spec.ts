import {test,expect} from '@playwright/test'

test('After a blunder in a live game a red button explains it and plays the bad and the good line',async({page,request})=>{
  await page.setViewportSize({width:1440,height:900})
  // 1. e4 d5 2. Qg4?? Bxg4: the queen is lost.
  let game=await(await request.post('/api/games',{data:{color:'w',elo:1500}})).json()
  for(const move of ['e2e4','d7d5','d1g4','c8g4'])game=await(await request.post(`/api/games/${game.id}/moves`,{data:{move,version:game.version,revision:game.revision,actor:game.turn==='w'?'human':'maia'}})).json()
  await page.addInitScript(id=>localStorage.setItem('chess-coach-game',id),game.id)
  await page.goto('/')
  await page.getByRole('button',{name:'Continua partita',exact:true}).click()
  const button=page.getByRole('button',{name:'Perché è un blunder'})
  await expect(button).toBeVisible({timeout:30000})
  const seen=page.waitForResponse(r=>r.url().endsWith('/blunder/seen'))
  await button.click()
  expect((await seen).status()).toBe(200)
  const panel=page.getByRole('dialog',{name:'Perché è un blunder'})
  await expect(panel).toContainText('2. Qg4')
  await expect(panel).toContainText('Bxg4')
  await expect(panel.getByRole('button',{name:/^Dopo la tua mossa \(Qg4\)/})).toHaveAttribute('aria-pressed','true')
  await panel.getByRole('button',{name:'Mossa successiva della variante'}).click()
  await expect(panel.getByRole('status').first()).toContainText('Bxg4')
  const good=panel.getByRole('button',{name:/^Mossa migliore/})
  await good.click()
  await expect(good).toHaveAttribute('aria-pressed','true')
  await expect(panel.getByRole('status').first()).not.toContainText('Qg4')
  await page.screenshot({path:'test-results/blunder-alert.png'})
  await expect(panel).toContainText('Se però annulli la mossa')
  await panel.getByRole('button',{name:/Chiudi/}).click()
  expect((await(await request.get('/api/games/'+game.id)).json()).assistedPlies).toEqual([])
  // A sound move afterwards takes the button away.
  await page.locator('[data-square="g1"]').click();await page.locator('[data-square="f3"]').click()
  await expect(button).toHaveCount(0,{timeout:30000})
})

test('Undoing a blunder after reading why makes the move played again assisted',async({page,request})=>{
  // 1. e4 e5 2. Qf3 Nc6 3. Qxf7+?? Kxf7: the queen for a pawn.
  let game=await(await request.post('/api/games',{data:{color:'w',elo:1500}})).json()
  for(const move of ['e2e4','e7e5','d1f3','b8c6','f3f7','e8f7'])game=await(await request.post(`/api/games/${game.id}/moves`,{data:{move,version:game.version,revision:game.revision,actor:game.turn==='w'?'human':'maia'}})).json()
  await page.addInitScript(id=>localStorage.setItem('chess-coach-game',id),game.id)
  await page.goto('/')
  await page.getByRole('button',{name:'Continua partita',exact:true}).click()
  const seen=page.waitForResponse(r=>r.url().endsWith('/blunder/seen'))
  await page.getByRole('button',{name:'Perché è un blunder'}).click({timeout:30000})
  await seen
  await page.getByRole('button',{name:'Annulla ultima mossa',exact:true}).click()
  await expect(page.getByRole('button',{name:'Perché è un blunder'})).toHaveCount(0)
  await expect.poll(async()=>(await(await request.get('/api/games/'+game.id)).json()).assistedPlies).toEqual([4])
})
