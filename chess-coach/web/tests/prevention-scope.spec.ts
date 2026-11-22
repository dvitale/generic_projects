import {test,expect} from '@playwright/test'

test('a position where few moves hold says so at once, then names the threat and what the holding moves do',async({page,request})=>{
  // A position of its own: the suite shares one database.
  const fen='3r3k/8/5KQ1/8/8/8/8/8 w - - 0 1'
  let game=await(await request.post('/api/games',{data:{fen,color:'w'}})).json()
  game=await(await request.post(`/api/games/${game.id}/moves`,{data:{move:'g6g8',version:0,revision:0,actor:'human'}})).json()
  const job=await(await request.post(`/api/games/${game.id}/analysis`,{data:{}})).json()
  await expect.poll(async()=>(await(await request.get('/api/jobs/'+job.jobId)).json()).status).toBe('complete')
  await page.route('**/api/prevention',async route=>{
    const catalog=await(await route.fetch()).json()
    await route.fulfill({json:{...catalog,positions:catalog.positions.filter((p:{gameId:string})=>p.gameId===game.id)}})
  })
  // The real survey finds many holding moves here: the texts of a narrow position are put in its place, gated as the server does.
  const scope=(failures:number)=>({total:32,safe:2,narrow:true,message:'Qui reggono solo 2 mosse su 32: prima di cercarla, chiediti che cosa minaccia il Nero.',
    threat:failures>=2?'Se il Bianco passasse, il Nero giocherebbe …Nxf3+.':null,ways:failures>=3?'Reggono solo mosse con tempo: una attacca l’alfiere in h5.':null,failures,threatAfter:2,waysAfter:3})
  for(const path of ['sessions','attempts'])await page.route('**/api/prevention/*/'+path,async route=>{
    const body=await(await route.fetch()).json()
    await route.fulfill({json:{...body,scope:scope(body.scope?.failures??0)}})
  })
  await page.goto('/')
  await page.getByRole('button',{name:'Blunder prevention',exact:false}).click()
  const note=page.getByRole('region',{name:'Cosa cercare'})
  await expect(note).toContainText('Qui reggono solo 2 mosse su 32')
  await expect(note).toContainText('Dopo 2 tentativi sbagliati ti indico la minaccia.')
  await expect(note).not.toContainText('giocherebbe')
  // Three blunders in a row: the game move, then two more queens given away.
  for(const [n,to,san] of [[1,'g8','Qg8+'],[2,'e8','Qe8+'],[3,'h7','Qh7+']] as const){
    await page.locator('[data-square="g6"]').click();await page.locator(`[data-square="${to}"]`).click()
    await expect(page.getByRole('region',{name:'Tentativi sbagliati'})).toContainText(san,{timeout:30000})
    await expect(page.getByRole('heading',{name:'↻ Riprova una mossa diversa'})).toBeVisible()
    await expect(page.locator('[data-square="g6"] img')).toBeVisible()
    await expect(page.getByRole('button',{name:'Mostra una mossa sicura'})).toBeEnabled()
    if(n===1)await expect(note).not.toContainText('giocherebbe')
    if(n===2){await expect(note).toContainText('il Nero giocherebbe …Nxf3+');await expect(note).not.toContainText('mosse con tempo');await expect(note).toContainText('Al 3º tentativo sbagliato')}
  }
  await expect(note).toContainText('Reggono solo mosse con tempo: una attacca l’alfiere in h5.')
  await page.screenshot({path:'test-results/prevention-scope.png'})
})
