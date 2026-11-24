import {test,expect} from '@playwright/test'

test('a book game can be read move by move, and the moves already played can be browsed while guessing',async({page})=>{
  await page.goto('/?section=lessons')
  const card=page.locator('.walk-card').filter({hasText:'Partita 3:'})
  await card.getByRole('button',{name:'Leggi la partita'}).click()

  // Reading: no guessing, the bar and the arrow keys go through the whole game.
  const reader=page.getByRole('region',{name:'Leggi la partita'})
  await expect(reader.locator('.eyebrow')).toContainText('LEGGI LA PARTITA 3 · 0 DI')
  const bar=page.getByLabel('Navigazione della partita')
  await expect(bar).toContainText('Inizio')
  await page.keyboard.press('ArrowRight');await page.keyboard.press('ArrowRight')
  await expect(bar).toContainText('1…d5')
  await expect(page.getByRole('region',{name:'Mossa mostrata'})).toContainText('RISPOSTA DELL’AVVERSARIO')
  const list=page.getByLabel('Mosse della partita')
  await list.getByRole('button',{name:'Nf3',exact:true}).click()
  await expect(page.getByRole('region',{name:'Mossa mostrata'})).toContainText('2.Nf3')
  await expect(page.getByRole('region',{name:'Mossa mostrata'})).toContainText('MOSSA DA INDOVINARE · IL BIANCO')
  await bar.getByRole('button',{name:'Ultima posizione'}).click()
  await expect(page.getByRole('region',{name:'Fine della partita'})).toContainText('FINE · 1-0')
  await bar.getByRole('button',{name:'Posizione iniziale'}).click()
  await page.keyboard.press('ArrowRight');await page.keyboard.press('ArrowRight')

  // From here on the moves are guessed: the list stops at the position to play.
  await reader.getByRole('button',{name:'Indovina da qui →'}).click()
  const panel=page.getByRole('region',{name:'Segui la partita'})
  await expect(panel.locator('.eyebrow')).toContainText('MOSSA 2 DI')
  await expect(list.getByRole('button')).toHaveText(['d4','d5'])
  await panel.getByRole('button',{name:'Mostra la mossa'}).click()
  await expect(panel.getByRole('status')).toContainText('→ Nf3: mostrata, non conta nel punteggio.')
  await expect(page.getByLabel('Punteggio')).toHaveText('0 su 0 trovate · 1 mostrate')
  await expect(list.getByRole('button')).toHaveText(['d4','d5','Nf3'])

  // Going back shows an earlier position, read-only, and returns to the current one.
  await bar.getByRole('button',{name:'Mossa precedente'}).click()
  const past=page.getByRole('region',{name:'Mosse già giocate'})
  await expect(past).toBeVisible()
  await expect(page.getByRole('region',{name:'Mossa mostrata'})).toContainText('1…d5')
  await past.getByRole('button',{name:'Torna alla posizione attuale →'}).click()
  await expect(panel.getByRole('button',{name:'Continua →'})).toBeVisible()
  await panel.getByRole('button',{name:'Continua →'}).click()
  await expect(panel.locator('.eyebrow')).toContainText('MOSSA 3 DI')
  await page.screenshot({path:'test-results/walk-navigation.png',fullPage:true})
})
