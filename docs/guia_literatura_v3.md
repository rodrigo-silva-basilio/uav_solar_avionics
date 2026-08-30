# A literatura do projeto — o que existe, o que citar, e o que não copiar

**Versão:** 2, 7 de agosto de 2026. Substitui a v1.
**Âmbito:** trabalho anterior do IST diretamente relacionado com este projeto.

Este documento existe por três razões, e nenhuma delas é "fazer revisão bibliográfica".

**Primeira: fechar buracos de defesa.** Existe trabalho no IST sobre praticamente todos os
componentes deste projeto. Não o citar parece falha de revisão, sobretudo porque os orientadores
se conhecem entre si.

**Segunda: posicionar.** Duas destas teses têm fraquezas metodológicas que são exatamente aquilo
que este projeto faz melhor. Isso não se diz com arrogância, diz-se com números.

**Terceira, e a mais subvalorizada: mapear equipamento.** As teses dizem-te que instrumentos
existem no edifício. O ensaio de bancada de outubro está limitado a Nível 1.5 por falta de
instrumentos, e foi a leitura de uma tese que revelou a existência de uma fonte simuladora de
painéis.

---

## Índice

| Parte | Assunto |
|---|---|
| **A** | O mapa: o que existe e onde |
| **B** | Novoa Rodríguez (TSB, 2021) — o MPPT vizinho |
| **C** | Parada (LEEUAV, 2016) — o UAV solar vizinho |
| **D** | O achado principal: os 33% do Parada |
| **E** | O critério de convergência, e porque é a melhor citação do projeto |
| **F** | A lacuna que isto abriu no modelo de sombreamento |
| **G** | O programa LEEUAV, e o que ninguém lá fez |
| **H** | O que citar, e com que enquadramento |
| **I** | O que não copiar |
| **J** | Itens em aberto |

---

# PARTE A — O mapa

| Trabalho | Onde | Ano | O que tem que interessa |
|---|---|---|---|
| **Novoa Rodríguez** | IST, MEEC, or. Sónia Pinto | 2021 | boost síncrono + MPPT construído e medido |
| **Parada** | IST, MEAero, or. André Marta | 2016 | UAV solar, orçamento energético, janela de missão |
| **Saloio et al.** | IST DEEC/IT + CIAFA, *Vehicles* 5(4) | **2023** | **revisto por pares**; UAV solar completo, ensaiado |
| **Athayde, Moutinho & Azinheira** | *Robotics* 13(3):51 | **2024** | **revisto por pares**; validação HIL, no próprio grupo |
| **Branco** | IST, MEMec, or. J. P. N. Torres e A. Moita | **2024** | térmica de células em UAV; numérico, sem ensaio |
| **AtlantikSolar / Oettershagen et al.** | ETH Zurich | 2015– | **a asa deste projeto**; 88 células E60, 81 h contínuas |
| Novoa → prog. Técnico Solar Boat | | | precedente de eletrónica de potência |
| Parada → prog. LEEUAV | IST/UBI/FEUP, LAETA | 2013– | programa multi-institucional, várias teses |
| Marta & Gamboa (artigo) | revisto por pares | | caracterização da C60 |
| Baião | IST, or. André Marta | jul 2017 | estimativa de energia restante a bordo |

**Regra de nível de evidência:** o artigo revisto por pares vale mais que qualquer tese. Uma tese
vale como precedente e como mapa, **não como fonte técnica**. Nunca copiar um número sem refazer a
conta.

`[F]` **E a regra alargou-se a 20 de agosto: cinco trabalhos lidos, cinco com erros aritméticos ou
factuais no corpo, incluindo o artigo revisto por pares.** Ver a Parte I.

---

# PARTE B — Novoa Rodríguez, *Desenvolvimento de um sistema de MPPT para o projeto Técnico Solar Boat*

IST, MEEC, setembro de 2021, orientação de Sónia Pinto.

## B.1 O sistema

Boost síncrono a 80 kHz, painel → bateria 12S Li-Po de 50.4 V, Teensy 3.2, P&O / condutância
incremental / lógica difusa. Protótipo soldado, ensaiado ao sol, com carga completa de bateria de
45.5 V a 50.4 V documentada.

## B.2 O que retirar

**1. O varrimento de duty, e as suas duas funções.** Ele usa-o para (i) validar *a posteriori* que
o MPP encontrado pelo P&O coincide com o máximo da curva levantada por varrimento, e (ii) como
mitigação padrão para sombreamento parcial, combinando tracker local com varrimento periódico da
curva P-V completa.

O (i) é o mais útil e não estava na matriz de sete testes. É barato e transforma "o P&O convergiu"
em "o P&O convergiu para o máximo verdadeiro". **Acrescentado à matriz do HITL.**

**2. A fonte simuladora de painéis fotovoltaicos.** O ensaio de carga completa foi feito com uma
fonte simuladora, não com sol. `[I]` Confiança ~70% em que o equipamento continua no DEEC. Custo
de verificar: uma pergunta.

**3. A decomposição analítica de `η(δ)` por termo de perda.** Quatro termos (DCR da bobine, ESR do
condensador, comutação, condução), cada um normalizado a `Po`, colapsados numa expressão de uma
variável, com gráfico de eficiência *e* de perdas relativas contra duty. Formato reutilizável para
o relatório: permite dizer *qual* componente domina.

**4. Critério de terminação de carga a 5% da capacidade.** Referência concreta para a malha CC.

## B.3 Onde este projeto está à frente, e é verdade

- **A tese não tem projeto de controlo.** Sem compensador, sem modelo em pequenos sinais, sem
  Bode, sem margem de fase, sem discussão de estabilidade. O P&O perturba o **duty diretamente**
  (os step sizes das tabelas 6.1 e 6.3 vêm em δ). `[F]` Verificado no índice e no corpo.
- **Dead-time gerado por resistências de gate assimétricas com díodo**, para tornar a subida mais
  lenta que a descida. Funciona, é analógico, não é determinístico nem mensurável. O HRTIM do G474
  fá-lo em hardware com valor conhecido.
- **Eficiência acima de 95% sem uma única incerteza declarada.** A secção 6.3 diz que se mede "com
  rigor" e não identifica um instrumento nem uma exatidão. Pior: a secção 5.2.1 diz que se decidiu
  não medir a corrente de saída na placa, deixando-a ao BMS — não é óbvio de onde veio o `Po` do
  gráfico de eficiência.

## B.4 Onde ele está à frente, e convém não esquecer

**Uma placa física, ensaiada ao sol, com uma carga completa de bateria documentada.** Ele tem
evidência; este projeto tem rigor de projeto. As duas coisas contam.

## B.5 A citação que fecha a questão do HITL

Na secção 6.2 ele escreve explicitamente que, como os ensaios dependem das condições atmosféricas,
**não foi possível fazer uma comparação válida entre algoritmos**. Testou os três ao ar livre em
dias diferentes e só conseguiu concluir que funcionam.

`[F]` **Uma tese do IST, no mesmo departamento, a admitir a limitação que o PIL resolve.** É melhor
justificação metodológica para o HITL do que qualquer referência internacional, porque é local e é
uma admissão do próprio autor.

---

# PARTE C — Parada, *Conceptual and Preliminary Design of a Long Endurance Electric UAV*

IST, MEAero, novembro de 2016, orientação de André Marta.

## C.1 O sistema

Parte do **LEEUAV**, projeto de três centros: AeroG na UBI, IDMEC no IST, INEGI na FEUP, todos sob
o LAETA. Missão de vigilância: subir 1000 m em 10 minutos, cruzeiro de 8 horas e 200 km no
equinócio, a 7.53 m/s, a 1300 m de altitude. Asa de 5 m, cauda em V, motor traseiro.

## C.2 O sistema de energia, e as sobreposições

| | LEEUAV | Este projeto |
|---|---|---|
| Células | **SunPower C60** | **SunPower C60** |
| Número | 52 (28 centro + 2×12 laterais) | 84 |
| Área | 0.798 m² | — |
| Bateria | 3S LiPo, 11.1 V | 6S12P Li-ion, 24 V |
| MPPT | **Genasun GV-10, COTS, 140 W** | **projeto próprio, ~275 W** |
| Pico no MPPT | ~125 W (junho) | — |

**A mesma célula.** A física ao nível da célula transfere-se inteira, e qualquer caracterização
experimental da C60 feita nesse programa é reutilizável.

## C.3 A cadeia de eficiências, e o que ela revela

| `η_panels` | `η_camber` | `η_MPPT` | Total |
|---|---|---|---|
| 20% | **90%** | **92%** | 16.7% |

**Sobre o `η_MPPT` de 92%.** O Genasun foi **medido** noutra tese do programa com eficiência média
de **88.84%**. A tese descarta esse valor a favor do mínimo do fabricante, 92%, com o argumento de
que a introdução dos circuitos de medição pode ter degradado o resultado.

`[F]` **88.84% medido, descartado a favor da folha de dados.** Duas leituras:

1. É um **benchmark do IST, medido, para a mesma função**. Comparação legítima.
2. A decisão é exatamente o que o guia de bancada existe para não fazer. Se a instrumentação
   degrada a medição, quantifica-se a degradação; não se substitui a medição pela especificação.
   **Exemplo negativo citável, e mais forte que o do TSB** porque aqui o autor tinha um número
   medido e escolheu não o usar.

**Sobre o `η_panels` de 20%.** O valor medido foi ~17.6%, num ensaio estático de 6h47 no IST com
piranómetro, com o painel a 35.1 °C em média. A tese sobe-o para 20% assumindo que em voo há
convecção forçada e altitude maior. `[I]` **É uma assunção otimista e não verificada**, e não tem
margem de erro associada. Vale como aviso: a eficiência das células degrada com a temperatura, e o
número de catálogo (22.6% a 25 °C) não é o número de voo.

---

# PARTE C-bis — Saloio et al., *Vehicles* 5(4):1863–1877, 2023

IST DEEC e Instituto de Telecomunicações, com o Centro de Investigação da Academia da Força Aérea.
**Revisto por pares**, e o trabalho português mais próximo deste projeto. Encontrado a 20 de agosto.

## C-bis.1 O sistema

UAV solar de vigilância, 4.33 kg de MTOM, 4.5 m de envergadura, 1.70 m² de asa com **1.27 m² de
células CIGS**, 80 W em cruzeiro a 8 m/s, 262 W em subida, **45.5 W de payload** com câmaras 360° e
computação a bordo. Otimização por NSGA-II sobre velocidade de cruzeiro e alongamento.

## C-bis.2 O achado principal, e é o que sustenta a coluna

`[F]` **O MPPT escolhido foi o Genasun GV-10-Li-16.7V.** O mesmo modelo que o programa LEEUAV
comprou em 2016 — o Parada, §3.2.3, especifica o **GV-10-Li-12.5V**, ou seja a mesma unidade noutra
variante de tensão de bateria, com a mesma saída máxima de 140 W. Justificado *"pelo desempenho comprovado em projetos semelhantes"*, 185 g,
eficiência anunciada de 96 a 98%.

**Sete anos depois, outro projeto português de UAV solar comprou o mesmo conversor de 140 W.** A
lacuna que este projeto ocupa deixa de ser um episódio de 2016 e passa a ser um padrão com dois
pontos independentes, o segundo revisto por pares.

## C-bis.3 A segunda medição abaixo da folha de dados

No ensaio de carga da bateria, a eficiência experimental média do MPPT foi **92.4%**, *"ligeiramente
abaixo do esperado"*, contra os 96 a 98% anunciados.

Junta ao **88.84% medido** do programa LEEUAV: duas medições independentes do mesmo dispositivo,
ambas abaixo da especificação.

**Cuidado obrigatório na citação.** O "~96%" que aparece no resumo é uma medição **diferente**, de
sistema completo, noutro ensaio. Citar o 92.4% sem identificar o ensaio é fazer ao artigo o que este
guia critica no Parada.

## C-bis.4 A cadeia de área, e o que ela mostra

Eles encadeiam **três** fatores: 75% da área de asa disponível para células, 91.5% de área utilizável
por curvatura do perfil (citando o Mermer), e ainda **10% de penalização adicional**.

`[I]` Confiança alta em que os três se sobrepõem parcialmente. **É a mesma classe de erro que este
projeto apanhou duas vezes** — no próprio fator de packing e na cadeia do João — e aqui está em
versão publicada e revista por pares. Serve como ilustração de que o problema é do campo, não de um
projeto. **Não serve como modelo a copiar.**

## C-bis.5 Duas corroborações independentes

| | Saloio 2023 | Este projeto |
|---|---|---|
| Área de células | 1.27 m² | 84 × C60 = **1.288 m²** |
| Carga de aviónica e payload | 45.5 W | 45 W |

`[F]` Confirmado a 20 de agosto: `ARRAY_CELL_AREA_M2 = 84 × 0.015333 = 1.288 m²`. **Os 45 W deixam
de ser estimativa própria e passam a ter ponto de comparação publicado.**

**E a diferença de potência enquadra a escala do conversor:** área quase igual, mas 1.27 m² a
alimentar um MPPT de 140 W contra 1.288 m² a alimentar ~275 W. A diferença não é a área, é a
tecnologia de célula — CIGS a 11.3–14.1% contra mono-Si a 22.04%.

## C-bis.6 A metodologia, que é a melhor citação para o HITL

Substituíram as células por uma **fonte DC programada** com perfis de irradiância — a média de
agosto, a do pior mês e a do período — precisamente porque as condições ao ar livre não são
repetíveis, e obtiveram autonomias comparáveis entre cenários: 6 h, 1 h 05 e 7 h 34.

`[I]` **É melhor citação do que o Novoa para fundamentar o HITL.** O Novoa é uma admissão de falha
— não conseguiu comparar algoritmos ao ar livre. O Saloio é uma **demonstração positiva** de que a
substituição funciona, local, e revista por pares.

## C-bis.7 O aviso que tem de acompanhar qualquer citação

`[I]` Confiança ~85%: **várias referências do artigo parecem fabricadas.** *"Smith, A.B.; Jones,
C.D., Modern Photovoltaics, Energy Sci. J. 2024"*, *"Green, M.; Brown, S., Thin-Film Solar Cells"*,
*"Murphy, K., Bio-Inspired UAV Design, J. Aeronaut. 2024"* — nomes genéricos, revistas inexistentes,
todas 2023–24, todas agarradas a parágrafos de enchimento.

Além disso a numeração está trocada — atribui os 91.5% do Mermer à referência [36], que é o Noth — e
a eficiência das células aparece como 11.3–14.1% no resumo, 11.3–12.3% na §6.5, 11.6% na conclusão e
12.9% na §6.6.

**Consequência prática: citar só pelas medições que fizeram** — o Genasun, os 92.4%, a arquitetura,
as áreas, a fonte DC. **Nunca pelas afirmações de literatura.**

---

# PARTE C-ter — Duas fontes menores, com utilidade específica

## C-ter.1 Athayde, Moutinho & Azinheira — dois artigos, não um

`[F]` **Referência confirmada a 20 de agosto.** Athayde, A.; Moutinho, A.; Azinheira, J.R.,
*"Experimental Nonlinear and Incremental Control Stabilization of a Tail-Sitter UAV with
Hardware-in-the-Loop Validation"*, **Robotics 2024, 13(3), 51**, DOI `10.3390/robotics13030051`,
publicado a 16 de março de 2024. Volume, número e artigo estão certos.

`[F]` **E há um segundo, que não estava neste guia.** Athayde, Moutinho & Azinheira, *"Incremental
Nonlinear Dynamics Inversion and Incremental Backstepping: Experimental Attitude Control of a
Tail-Sitter UAV"*, **Actuators 2024, 13(6), 225**. Este valida em HITL **e depois em voo real** com
ensaios interiores — a progressão simulação → HITL → experimental, que é exatamente a que esta
coluna segue.

`[I]` **É a melhor citação do conjunto para a metodologia**, porque demonstra a progressão completa
no mesmo grupo, e não apenas o degrau intermédio.

### C-ter.1.1 A ressalva honesta, e é importante

`[F]` **O HITL do Athayde é de nível superior ao deste projeto.** No artigo da *Robotics*, os
estimadores e controladores *"were then implemented in a microcontroller and validated in a
Hardware-in-the-Loop scenario"* — ou seja, o código corre no alvo. Este projeto corre firmware real
mas **num PC**, e é SIL, como a Parte B.5 do guia do HITL declara.

**Citar o Athayde como precedente e não referir esta diferença seria desonesto**, e um avaliador que
conheça o trabalho do próprio mentor nota. A formulação correta é: a técnica está estabelecida
localmente e com revisão por pares, e este trabalho aplica-a um nível abaixo na taxonomia,
declarando-o — em troca de um modelo de planta não-linear em malha fechada que uma fonte programada
não reproduz.

**Avisar o Alexandre antes de citar** — custa um mail e é o mentor.


## C-ter.2 Branco, IST MEMec, dezembro 2024, or. J. P. N. Torres e A. Moita

Gestão térmica de células solares em UAV, com dissipadores de microcanais e estudo em COMSOL.

**O que se retira, e não é o resultado dele.** A decomposição do mecanismo: o `V_OC` desce com a
temperatura por recombinação, o `I_SC` sobe ligeiramente por maior mobilidade mas não compensa, e o
fill factor desce por perdas resistivas. Dá um parágrafo de limitação, escrito corretamente.

`[I]` **E é, involuntariamente, o argumento para não fazer o que ele fez.** O resultado é que o
ganho do dissipador é maior a baixas velocidades e diminui com a velocidade do escoamento, porque a
convecção forçada do próprio voo já faz o trabalho. Para esta missão a temperatura é um derate a
declarar, não um subsistema a acrescentar — e o modelo já o declara, com NOCT de 45 °C.

**Não usar os 0.3–0.5%/°C genéricos dele.** A C60 tem coeficiente próprio na folha de dados.

`[F]` **A tese é inteiramente numérica**, sem uma única medição: *"a numerical study to be
implemented experimentally in a future work"*. Passou, com o Fernando Lau no júri. **É a calibração
correta do padrão real do campo**, e vale a pena tê-la em mente antes de julgar severamente o
próprio trabalho.

## C-ter.3 Oettershagen 2017, *arXiv:1703.07385* — a fonte primária da AtlantikSolar

Relatório técnico do ETH Zurich sobre modelação de potência solar, verificado contra dados de voo do
AS-2. **É a fonte primária para tudo o que este projeto afirma sobre a aeronave de referência**, e
foi lido a 20 de agosto.

### C-ter.3.1 A célula é E60, e o Parada engana-se

`[F]` **Resolvido.** O relatório escreve *"the loss factor `c₁ = 0.3 %/K`, applicable to
AtlantikSolar's SunPower **E60** solar cells, is extracted from solar cell manufacturer data sheets"*,
e a bibliografia lista *"SunPower. (2013). E60 solar cell. Data sheet."*

**O Parada (§1.4) diz C60. Está errado**, e é o sétimo erro catalogado neste guia — ver Parte I.

`[I]` **Não muda o argumento do packing.** A E60 e a C60 são a mesma célula pseudo-quadrada de
125 mm da SunPower, com eficiências de STC próximas — o relatório dá `η_sm^STC = 23.7%` para a E60,
e a folha de dados da C60 dá 22.04% neste projeto. Muda a precisão da citação.

### C-ter.3.2 A área de módulos, e o packing confirmado com números

A Tabela 1 dá as seis áreas de módulo do AS-2:

```
A[1,3,4,6] = 0.184 m²   ×4
A[2,5]     = 0.307 m²   ×2
                          → 1.350 m²
```

E `88 × 0.015333 = 1.349 m²`. **Fecha ao milímetro quadrado.**

| | Área |
|---|---|
| AtlantikSolar AS-2, demonstrado em voo | **1.350 m²** |
| Este projeto, 84 células | **1.288 m²** |
| Fração da área demonstrada | **95.4%** |

`[F]` **A premissa de packing está confirmada quantitativamente contra a fonte primária.** Não é
"84 é menos que 88"; é 95.4% de uma área medida numa aeronave que voou 81.5 horas contínuas com
aquela asa.

### C-ter.3.3 O achado que mexe no orçamento: os 12 K

`[F]` **O AS-2 mediu em voo uma subida de temperatura de módulo de ~12 K sobre o ar ambiente**, à
velocidade de cruzeiro e aproximadamente à insolação máxima (`P_solar ≈ 265 W`). Equação (10) do
relatório, com `ΔT_max ≈ 12 °C`.

**O modelo deste projeto usa NOCT de 45 °C, que a 1000 W/m² dá 31.2 K.**

| | ΔT a 1000 W/m² |
|---|---|
| Modelo NOCT, `params.py` | **31.2 K** |
| Medido em voo, AS-2 | **12.0 K** |
| Diferença | **19.2 K** |

Com `0.3%/K`, isso são **5.78% de colheita a menos**, ou **~356 Wh** sobre a referência de 6171 Wh.

`[F]` **É maior do que a maior incerteza de modelo declarada, que são 239 Wh — e está do lado
conservador.** O NOCT assume 1 m/s de vento; a asa vai a 8 a 10 m/s, e a convecção forçada do voo é
precisamente a razão pela qual o AS-2 mede 12 K e não 31.

`[I]` Confiança média-alta em que a transferência é legítima: mesma classe de célula, mesma
montagem em extradorso, velocidades de cruzeiro comparáveis. Confiança média no valor exato, porque
o ambiente e a altitude diferem e o relatório dá um único ponto.

**O que fazer com isto:** não trocar o NOCT por 12 K sem mais evidência — um ponto de voo não é uma
curva. **Declarar a conservadorismo com o número.** Um modelo que se sabe pessimista em ~356 Wh, e
que o diz, é mais forte do que um modelo que acerta por acaso.

### C-ter.3.4 E dois avisos sobre MPPT que interessam à bancada

`[F]` **O MPPT do AS-2, medido em laboratório, atinge 97% no máximo mas cai para 70% a baixa
potência de entrada.** Para projeto conceptual usam 95% constante, que dizem ser bom ajuste na maior
parte da gama.

`[F]` **E em voo, a baixa irradiância, os MPPT falham em seguir o ponto de máxima potência.** O
relatório documenta-o a partir das tensões registadas, até `t = 7.77 h`, e classifica-o como
comportamento sub-ótimo que *"needs improvement"*.

`[I]` **Terceiro caso independente de MPPT comercial abaixo da especificação, e o primeiro medido em
voo.** Junta ao 88.84% do programa LEEUAV e ao 92.4% do Saloio. E é o mais relevante para o caso de
baixa irradiância deste projeto: não é só eficiência que cai, é **o seguimento que falha**.

---

# PARTE D — O achado principal: os 33% do Parada

## D.1 O resultado

<citação do resumo> No equinócio de março a autonomia atinge **7.5 h**; no de setembro sobe para
quase **10 h**. Mesmo avião, mesmo local (Pampilhosa da Serra, 1300 m).

**33% de variação de autonomia só pela altura do ano.** Convergência independente com a conclusão
central deste projeto, dez anos antes, no mesmo departamento.

## D.2 A explicação da tese está errada

`[F]` **Confirmado contra o original a 20 de agosto.** O resumo alargado, secção 6, escreve:
*"During the September equinox, there is an higher amount of solar power when compared with the
March equinox, explained by an increase on the angle of incidence of solar beam irradiation."* A
explicação geométrica está mesmo lá, e é a única que a tese dá.

**Isso verifica-se com as equações da própria tese, e corre ao contrário.**

Fator de excentricidade da órbita (eq. 5.8), `e = 1 + 0.03344·cos(j′ − 0.048869)`:

```
março   (dia 80):   j′ = 1.3761 rad   →   e = 1.0081
setembro (dia 266): j′ = 4.5754 rad   →   e = 0.9938
```

Declinação (eq. 5.3): **0.24° em março, 0.02° em setembro.** Ambas efetivamente nulas.

`[F]` **A geometria solar favorece março em 1.4%.**

**Refeito de forma independente a 20 de agosto**, com `e = 1 + 0.03344·cos(j′ − 0.048869)` e
`j′ = 2π·d/365.25`:

| | `j′` | `e` |
|---|---|---|
| março, dia 80 | 1.3762 | **1.00806** |
| setembro, dia 266 | 4.5758 | **0.99384** |

Rácio **1.0143**, ou seja março ganha **1.43%**. Bate com o que já estava escrito.

`[I]` **A declinação não se reproduz.** Com a fórmula de Cooper, `δ = 23.45·sin(360(284+d)/365)`,
dá −0.40° em março e −1.01° em setembro, não os 0.24° e 0.02° que este guia regista. Perto do
equinócio a declinação cruza zero e é onde as fórmulas mais divergem, portanto o desacordo é
provavelmente de fórmula. **Não afeta a conclusão** — 0.2° de declinação é irrelevante contra 1.43%
de excentricidade — mas os dois valores exatos continuam por confirmar contra a eq. 5.3.

## D.3 A causa verdadeira está na Figura 5.2, que ele publica e não interroga

O índice de céu limpo `kc`, calculado a partir de ~16800 medições de satélite por local entre 2004
e 2005. Comparando março (coluna 3) com setembro (coluna 9):

| Hora | março | setembro | rácio |
|---|---|---|---|
| 07h | 0.021 | 0.118 | **5.7×** |
| 08h | 0.221 | 0.425 | **1.92×** |
| 09h | 0.449 | 0.625 | 1.39× |
| 12h | 0.740 | 0.839 | 1.13× |
| 15h | 0.968 | 1.074 | 1.11× |
| 16h | 1.253 | 1.252 | 1.00× |

**Setembro é sistematicamente mais limpo, e a diferença concentra-se de manhã.** É o clima do
interior centro: março com nebulosidade de fim de inverno, setembro com o fim do verão seco.

A tabela 5.4 confirma a assinatura. Março: cruzeiro das **10:49 às 18:23**. Setembro: das **8:28
às 18:26**. **As horas de fim coincidem a três minutos. Toda a diferença de 2h24 está do lado da
manhã**, exatamente onde o `kc` diverge por 1.4 a 1.9×.

## D.4 A ressalva honesta

`[F]` **Parte da diferença é política de gestão de energia, não física, e isso está confirmado.**
Em março, *"cruise would start at the hour of the day in which solar power equals the minimum
required for steady flight"*. Em setembro a hora de arranque foi mexida deliberadamente, *"so that
when solar power alone allows steady flight the whole storage system is virtually empty"*, ficando
o início do cruzeiro alimentado por baterias enquanto a potência solar sobe.

`[F]` **Correção de uma versão anterior deste guia.** Escrevi que a hora de início tinha sido
*antecipada*. **O original diz `delayed`.** As duas leituras não fecham uma com a outra: atrasar o
arranque não esvazia o armazenamento, ao passo que antecipá-lo esvazia — e o texto descreve
precisamente o efeito de antecipar. **O mecanismo está ambíguo na fonte**, e o parágrafo seguinte
não o esclarece. Reter: houve intervenção deliberada na hora de arranque, e a direção exata dessa
intervenção não é dedutível do que está escrito.

Mas a política só é possível porque há excedente, e o excedente vem do `kc`. **A origem continua
meteorológica.**

Confiança: **alta** em que a explicação geométrica está errada, agora com o balanço de
excentricidade refeito de forma independente; **alta** na atribuição meteorológica; **baixa-média**
na cadeia exata via política de arranque, revista em baixa depois de ler o original.

## D.5 Uma reserva metodológica sobre a matriz do `kc`

A matriz tem valores de 24.2, 16.3, 46.1 e **75.4** nas linhas do nascer e pôr do sol. Um índice de
céu limpo acima de 1 significa radiação medida superior à de céu limpo, o que é fisicamente
impossível fora de realce momentâneo por bordo de nuvem.

`[I]` **São artefactos numéricos de dividir por um valor de céu limpo próximo de zero.** O produto
final é pequeno porque multiplicam um `Ghc` quase nulo, portanto o efeito é provavelmente limitado
— mas a tese não discute isto, e as horas afetadas são precisamente as do início do cruzeiro, que é
onde a diferença março/setembro se joga. Confiança média em que não altera a conclusão.

---

# PARTE E — O critério de convergência, e porque é a melhor citação do projeto

`[F]` **Confirmado no original a 20 de agosto, e é ainda mais forte do que estava escrito.**

O resumo alargado, secção 6: *"Both spring and autumnal equinox dates were inserted in the loop and
since it is not specified for which one the endurance requirement must be fulfilled, the design is
considered converged if cruise surpasses the 8 hour mark in at least one of them."*

**E a ambiguidade está no próprio enunciado do requisito**, não na interpretação do autor. O
capítulo 2 escreve o requisito como *"Fly for 8 hours in the equinox (21 March or 21 September)"* —
com o "ou" a preto e branco.

E os números da tabela 5.4:

| | 2 baterias | 3 baterias |
|---|---|---|
| março | **7h34** ✗ | 8h22 ✓ |
| setembro | 9h58 ✓ | 11h01 ✓ |

`[F]` **Com as duas baterias de projeto, março não cumpre.** Confirmado: *"all exceeding solar
energy can be stored with 2 3S LiPo batteries (...) which leads to an endurance of 7 hours and 34
minutes. The LEEUAV only reaches the 8 hour mark with a third battery in line that is not used for
solar energy storage but allows to extend endurance throughout the period of solar energy
deficit."* E setembro: *"steady flight is prolonged to 9 hours and 58 minutes."*

## E.1 A cadeia de eficiências, confirmada e com um desvio novo

A Tabela 3 do resumo alargado dá a cadeia de colheita:

| `η_panels` | `η_camber` | `η_MPPT` | `η_energy` |
|---|---|---|---|
| 20% | 90% | 92% | **16.7%** |

`[F]` **O produto não fecha.** `0.20 × 0.90 × 0.92 = 0.1656`, ou seja **16.56%**, que arredonda a
16.6 e não a 16.7. Desvio de 0.85% relativo.

`[I]` É pequeno e provavelmente sem consequência — precisaria de `η_MPPT = 92.8%` ou
`η_panels = 20.17%` para fechar. Mas **é o sexto erro aritmético catalogado neste guia**, e o
primeiro encontrado numa tabela de três fatores que qualquer leitor consegue verificar de cabeça.

**E confirma dois números que este guia usa em toda a parte:** o `η_camber` de 90% e o `η_MPPT`
assumido de 92%. Ambos estão no original, ambos são estimativas de fabricante e de ensaios do
Ferreira, e é contra os 92% que o 88.84% medido tem de ser lido.

**Um projeto de UAV solar do IST declarou-se convergido contra um requisito de "8 horas no
equinócio" escolhendo o equinócio favorável.**

Não é má-fé: o requisito estava mal especificado e o autor diz isso explicitamente. Mas é a
demonstração perfeita da reformulação deste projeto — **quando a janela de missão não é
especificada, o projeto escolhe a janela que o faz passar.**

**Se houver uma frase a citar em toda a bibliografia, é esta.** Não é preciso argumentar que a
janela domina: há um caso documentado em que ela decidiu se o requisito era cumprido.

---

# PARTE F — A lacuna que isto abriu no modelo de sombreamento

Este é o único achado que gera trabalho em vez de dar munição.

## F.1 O que a tese diz

As células seguem um perfil com curvatura. Numa série, a de menor irradiância limita a corrente de
todas. **As células mais próximas do bordo de ataque, com o menor ângulo de elevação, penalizam as
restantes**, sobretudo ao nascer e pôr do sol, e dependendo da orientação do avião. A tese aplica
um fator de **90%** para cobrir o efeito.

## F.2 Porque é uma lacuna aqui

É o mesmo mecanismo do `guia_sombreamento_v2.md` — desajuste em série por diferença de irradiância —
**num terceiro eixo que o modelo não trata**:

| Eixo | Efeito | Tratado? |
|---|---|---|
| Envergadura, entre painéis | diedro de 7° | **sim**, Parte H, fechado |
| Envergadura, contínuo | torção de 3° | **não** — fecha-se por comparação, ver F.4 |
| Zénite solar, asa nivelada | sol baixo | **sim**, Parte H.3 |
| **Corda, dentro do grupo** | **curvatura do perfil** | **não** |

## F.3 A avaliação

`[I]` Confiança média:

- **Não é risco de lock-up.** É um derate contínuo na energia colhida, e o argumento da Parte H.3
  aplica-se: morde ao nascer e pôr do sol, onde a potência absoluta é pequena.
- **Mas entra no orçamento energético da missão**, que é a coluna onde a conclusão é um défice. Se
  o balanço não tem fator de curvatura e o Parada usa 90%, **a energia colhida pode estar 5 a 10%
  otimista.** Contra um défice, isso importa.
- **Os 90% do Parada não são um resultado, são um número redondo.** Aplica um fator constante com
  base numa referência. Não é base sólida — mas o mecanismo é real.

## F.4 O que decide, e não é o modelo

A irradiância numa superfície inclinada de `β` escala com `cos β`, e o que estrangula o grupo é a
célula cuja normal mais se afasta do sol. **O que importa é a dispersão de inclinação dentro do
grupo em série**, não a inclinação média.

| Layout | Dispersão | Consequência |
|---|---|---|
| 2 fileiras a meia corda (caso LEEUAV, corda de 33 cm) | poucos graus | os 90% seriam conservadores |
| 4+ fileiras até perto do bordo de ataque | 2° a 20° | efeito real |

**Portanto a questão é geométrica, não computacional: quantas fileiras de células ao longo da
corda, e onde.** Se a resposta for "duas, a meia corda", fecha-se sem escrever código.

**A torção de 3° fecha-se a fortiori.** Mesmo mecanismo do diedro — inclinação da normal do painel
— e 3° é menos de metade dos 7° já demonstrados suaves demais para produzir desajuste relevante.
Ainda por cima distribuídos continuamente, portanto ~1° dentro de cada grupo de 28. `[I]`
Confiança alta.

## F.5 Ação recomendada — superada, e o que se fez em vez disso

`[F]` **Esta secção recomendava não modelar. Foi modelado, e o texto abaixo substitui a recomendação
original**, que era anterior à adenda de curvatura e nunca foi atualizada.

### F.5.1 Derivado, não lido

A `adenda_sombreamento_curvatura.md`, Parte L, construiu o modelo em vez de adotar os 90% do Parada.
Duas fileiras de células cobrindo `x/c` de 0.07 a 0.93, inclinações efetivas de **+5.6° e −10.9°**,
dispersão de **16.5°**, integrado ao longo de um dia equinocial a 40°N com o sol a percorrer todos
os azimutes:

| Cobertura da corda | Dispersão | `η_camber` diário |
|---|---|---|
| `x/c` 0.15 a 0.85 | 12.5° | 93.1% |
| **`x/c` 0.07 a 0.93** | **16.5°** | **90.0%** |
| `x/c` 0.05 a 0.97 | 17.8° | 89.0% |

**Intervalo defensável 86 a 94%**, conforme a curvatura do perfil, com valor central de 90.0%.

`[I]` **Convergência independente com um número que o Parada apresenta sem derivação.** Não prova
que ele tinha razão; prova que o número redondo dele está na ordem de grandeza certa para esta
classe de layout, o que é mais do que se podia dizer antes.

### F.5.2 E depois foi-se um nível mais fundo

Os 90% aplicam-se ao **feixe direto**. A radiação difusa chega de todas as direções e não sabe que a
asa é curva, portanto a penalização desvanece-se com ela. O `camber_factor.py` pesa pela fração
difusa do PVGIS, que varia de 26% num ano limpo a 56% num ano nublado:

| Fração difusa | `η_camber` efetivo |
|---|---|
| 26%, ano limpo | 0.926 |
| 40% | 0.940 |
| 56%, 2020 | **0.956** |

`[F]` O `params.py` tem `ETA_CAMBER = 0.958` como base de 2020, e o `window_sweep` **sobrepõe por
ano** — precisamente porque manter o fator constante subestimaria a perda nos anos limpos, que são
os que passam o piso de carga. **A cadeia fecha:** `0.56 + 0.44 × 0.90 = 0.956`.

### F.5.3 O que se aprendeu, e que a recomendação original teria perdido

`[F]` **A previsão preliminar de que o bypass nunca dispararia estava errada.** Dispara abaixo de
~20° de elevação solar, porque a dispersão de 16.5° deixa de ser pequena face à elevação. Com o
diedro isso exigia um zénite de 80°; com a curvatura chega a 70°.

`[I]` **É o argumento contra "registar como limitação e seguir".** A limitação declarada teria sido
*"a curvatura pode custar 5 a 10%"* — verdadeiro, e teria escondido o facto de que a mesma
geometria cria **múltiplos picos na curva P-V** com o sol baixo. Esse é um risco de seguimento, não
de derate, e não aparece numa estimativa de ordem de grandeza. Ver E.0.1 do guia do HITL.

### F.5.4 O que continua por verificar

| # | Item | Efeito se estiver errado |
|---|---|---|
| 1 | O perfil real desta asa | move `η_camber` dentro de 86 a 94% |
| 2 | A cobertura real da corda | move dentro de 89 a 93% |
| 3 | **Duas fileiras — derivado, não lido** | se forem 3+, a dispersão sobe e `η` desce |
| 4 | Azimute uniforme na integração | uma missão com rumo fixo dá melhor ou pior conforme o rumo |

**O item 3 é o que vale a pergunta a quem constrói a asa**, e é o mesmo item nº 3 da Parte J — agora
fechado do lado do packing pela AtlantikSolar, mas em aberto do lado do número de fileiras.

---

# PARTE G — O programa LEEUAV, e o que ninguém lá fez

`[F]` **A 20 de agosto isto deixou de ser inferência, e a 20 de agosto foi verificado contra a
fonte.** A página *Teses Orientadas* do André Marta no Fénix lista **cerca de cinquenta e cinco
dissertações de mestrado** de 2011 a julho de 2025, mais uma de doutoramento.

**A tabela abaixo é um extrato — só as de UAV — não a lista completa.** O resto é aeroelasticidade,
turbomáquinas, Formula Student, turbinas eólicas, segurança automóvel e foguetes. Isso importa
porque a afirmação forte tem de ser sobre a lista toda, e é: **percorrida integralmente, nenhuma
dissertação posterior a novembro de 2016 tem UAV solar por objeto.**

## G.1 A linha do UAV solar, e onde termina

| Tese | Data | Título, abreviado |
|---|---|---|
| Héctor Gonzalez | mar 2013 | Projecto, Construção e Teste do Sistema de Propulsão de um **UAV Solar** |
| Nuno Silva | jun 2014 | Projecto Paramétrico, Análise Aerodinâmica e Optimização de um **UAV Solar** |
| Tiago Ferreira | nov 2014 | Propulsão Híbrida para um UAV Eléctrico de Grande Autonomia |
| Duarte Figueiredo | nov 2014 | Piloto Automático e Estação de Solo para UAV |
| Mário Ramos | nov 2015 | Construção e Análise de um Protótipo de Asa de Baixo Peso de UAV |
| Miguel Borges | jun 2015 | Bancada de Ensaios em Túnel de Vento de Propulsão de UAV Eléctricos |
| Pedro Miller | jun 2015 | Sistema de Visão e Controlo Remotos para um UAV de Grande Alcance |
| **Luís Parada** | **nov 2016** | **Projecto Conceptual e Preliminar de um UAV Eléctrico de Grande Autonomia** |
| Tiago Baião | jul 2017 | Sistema de Monitorização de Energia para UAVs de Baixo Custo |
| Nuno Moita | abr 2018 | Optimização do Sistema Propulsivo a Hélice de Pequeno UAV |
| Nelson Cavaco | nov 2022 | Estação de Controlo de Solo para VANT de Elevado Alcance e Autonomia |

`[F]` **A última dissertação com a palavra "Solar" no título é a do Nuno Silva, junho de 2014.** A do
Parada já se intitula *UAV Eléctrico*. Depois dela, nada.

`[F]` **E a linha de energia migrou para hidrogénio.** Paulo Sá e Bernardo Alves, ambos dezembro de
2021, ambos pela Academia da Força Aérea: projeto estrutural e otimização multidisciplinar de um UAV
com pilha de combustível. O trabalho posterior em UAV é asa MAME (Gameiro e Vitor Silva, 2023;
Pedro Cardoso, 2024), deteção-e-evasão (Serrano 2022, Portugal 2023, Bruno Pedro 2024), hélices
(Vizeu 2023) e fuselagem (Pinheiro 2025).

`[F]` **Ninguém reprojetou o MPPT.** Um programa multi-institucional com dissertações dedicadas a
propulsão, aerodinâmica, estruturas, autopiloto, comunicações, monitorização de energia e estação de
solo comprou o conversor de potência e nunca voltou lá. É a lacuna que este projeto ocupa, e agora
está **documentada** em vez de inferida.

## G.2 E há um segundo fio, que é o do João

Isto não estava neste guia e devia estar. A mesma lista tem uma linha contínua de **otimização de
trajetória acoplada a projeto de aeronave**, sob o mesmo orientador:

| Tese | Data | Título, abreviado |
|---|---|---|
| Lourenço Lúcio | dez 2019 | Projecto Multidisciplinar de Aeronave e Optimização de Controlo de Trajectória |
| **David Alexandre** | **dez 2019** | **Trajectórias Fechadas de Dynamic Soaring para Missões de Vigilância com Veículos Aéreos** |
| Gonçalo Oliveira | jun 2021 | Projecto Aeronáutico e Optimização de Trajectória Acoplados de um UAV Eléctrico |
| Nuno Matos | dez 2021 | Optimização de Trajectória e Projecto Aeronáutico Concurrentes, ACC 2022 |
| Alexandre Palaio | dez 2024 | Projeto Preliminar de Foguete Sonda com Optimização de Trajetória |

`[I]` **O Gonçalo Oliveira 2021 é praticamente o enunciado da coluna do João**, e o David Alexandre
2019 é trajetórias fechadas para **missões de vigilância** — o mesmo tipo de missão deste projeto.
Confiança alta em que valem a pena para ele; confiança média em quanto transfere, porque não os li.

**Vale a pena passá-los ao João**, e vale a pena tê-los na revisão de literatura conjunta: mostra
que a coluna de trajetória tem precedente no mesmo grupo, tal como a de potência tem uma lacuna.

## G.3 Ressalvas

O Marta não é o único orientador do programa, e o LEEUAV envolve UBI e FEUP — o protótipo foi
construído pelo Luís Cândido na UBI, que não aparece nesta lista por não ser orientando dele. **A
afirmação forte é sobre o ramo IST/IDMEC.**

Por verificar: a lista da Moutinho, e se houve sucessor do Novoa no Técnico Solar Boat depois de
2021.

`[I]` **E o Saloio 2023 fecha o argumento pelo outro lado.** Não é só que o LEEUAV nunca voltou ao
MPPT: é que sete anos depois, outro projeto português de UAV solar, revisto por pares, comprou o
mesmo Genasun de 140 W. **Dois pontos independentes, o padrão persiste.**

---

# PARTE H — O que citar, e com que enquadramento

| Fonte | Onde no relatório | Enquadramento |
|---|---|---|
| Parada, critério de convergência | **introdução / reformulação** | a janela de missão decide se o requisito é cumprido |
| Parada, 7.5 h vs 10 h | reformulação | convergência independente, com causa corrigida |
| Parada, Genasun COTS 140 W | **justificação da coluna de eletrónica** | lacuna documentada, não preferência |
| Parada, 88.84% medido vs 92% assumido | guia de bancada | porque é que as incertezas se declaram |
| Parada, `η_camber` 90% | guia de sombreamento | mecanismo real, tratamento grosseiro |
| Novoa, secção 6.2 | **justificação do HITL** | comparação inválida ao ar livre |
| Novoa, `η > 95%` sem incertezas | guia de bancada | segundo exemplo negativo |
| Marta & Gamboa | modelo de sombreamento | fonte revista por pares para a C60 |
| **Saloio 2023, fonte DC a substituir o array** | **justificação do HITL** | **precedente positivo, local, revisto por pares** |
| **Saloio 2023, Genasun GV-10 em 2023** | **justificação da coluna** | **a lacuna persiste sete anos depois** |
| Saloio 2023, 92.4% medidos | guia de bancada | segunda medição abaixo da folha de dados |
| Saloio 2023, cadeia de três fatores de área | guia de sombreamento | o problema é do campo, não do projeto |
| Saloio 2023, 45.5 W de payload | orçamento energético | corrobora os 45 W deste projeto |
| **Athayde et al. 2024, *Robotics* 13(3):51** | justificação do HITL | validação HIL no próprio grupo |
| **Athayde et al. 2024, *Actuators* 13(6):225** | justificação do HITL | **HITL seguido de voo**: a progressão completa |
| Athayde: controlador no microcontrolador | **declaração de nível** | o dele é HIL, este é SIL; dizê-lo |
| **Oettershagen 2017, Tab. 1: 1.350 m² de módulos** | **premissa de packing** | este projeto usa 95.4% de uma área que voou |
| **Oettershagen 2017, eq. 10: ΔT ≈ 12 K em voo** | **derate térmico** | o NOCT deste projeto é pessimista em ~356 Wh |
| Oettershagen 2017, MPPT a 70% com pouca luz | guia de bancada, caso de baixa irradiância | terceiro MPPT comercial abaixo da especificação |
| AtlantikSolar, janela de 4 meses | **conclusão de missão** | setembro está fora dela por escolha, não por física |
| Branco 2024, mecanismo do derate térmico | limitações do modelo de painel | **usar a folha de dados da C60, não os 0.3–0.5% dele** |
| Marta, lista de orientação 2011–2025 | justificação da coluna | a lacuna, documentada

**Enquadramento do Parada:** citar como **precedente do programa de UAV solar do IST**, não como
trabalho equivalente. O objeto dele é projeto conceptual e preliminar de aeronave; a sobreposição
é o orçamento energético e a integração fotovoltaica.

**Enquadramento do Novoa:** citar como **precedente no bloco de eletrónica de potência**, não como
trabalho semelhante. O objeto dele é um MPPT para barco, sem restrição de massa, com 1.2 kW de
painéis e sem análise de missão.

**Nível de evidência:** onde houver artigo revisto por pares que diga o mesmo que uma tese, citar o
artigo. Demonstra que se distinguem níveis de evidência, e é uma diferença que se nota.

---

# PARTE I — O que não copiar

| # | O quê | Porquê |
|---|---|---|
| 1 | "O protótipo está pronto para produção" a partir de um ensaio (Novoa) | salto injustificado |
| 2 | Comutação CC/CV por máquina de estados (Novoa) | o seletor de mínimo não tem descontinuidade |
| 3 | 820 µF eletrolítico sem análise de ressonância de entrada (Novoa) | já apanhado neste projeto |
| 4 | Substituir uma medição pela especificação do fabricante (Parada) | é o oposto do guia de bancada |
| 5 | Subir a eficiência das células de 17.6% medidos para 20% assumidos (Parada) | assunção sem margem de erro |
| 6 | Convergir contra o melhor de dois cenários (Parada) | é o achado, não o método |

## I.1 Os erros aritméticos encontrados, para registo

**Cinco trabalhos lidos, cinco com erros no corpo — e um deles é revisto por pares.**

| Fonte | Erro |
|---|---|
| Novoa, eq. 3.17 | imprime `T = 1×10⁻⁵` mas o resultado (28 µH) só sai com `1.25×10⁻⁵`. Gralha, não erro de projeto |
| Novoa, secção 5.1.1.A | "LTC3049" para proteção OV/OC parece ser part number errado. `[I]` ~80% |
| Parada, tab. 5.3 | `Asolar = 0.0798 m²` para 52 células C60. São **0.798 m²**, casa decimal. Bate com 0.430 + 0.368 da mesma tabela |
| Parada, tab. 5.3 | imprime "A = 0.0.368" |
| Parada, tab. 5.4 vs texto | perdas de junho a 18.59% na tabela e 18.84% no texto |
| **Saloio 2023, referências** | **várias parecem fabricadas; ver C-bis.7.** `[I]` ~85% |
| **Saloio 2023, numeração** | atribui os 91.5% do Mermer a [36], que é o Noth; o Mermer é [35] |
| **Saloio 2023, eficiência das células** | 11.3–14.1% no resumo, 11.3–12.3% na §6.5, 11.6% e 12.9% nas conclusões |
| **Parada, Tab. 3 do resumo alargado** | `0.20 × 0.90 × 0.92 = 16.56%`, imprime **16.7%** |
| **Parada, §1.4** | diz que a AtlantikSolar usa células **C60**; o ETH diz **E60** na fonte primária |
| **Branco 2024** | data o efeito fotovoltaico em 1893; a frase seguinte diz "quase 50 anos depois de Becquerel" a referir 1883, o que só fecha com 1839 |
| **Branco 2024** | afirma que Lindmeyer levou o silício a 50% de eficiência. Errado por um fator de ~3.5 |
| **Branco 2024** | usa a geometria de microcanais de uma referência com HFE7100 (1523.7 kg/m³, laminar) para ar (1.204, turbulento), **depois de escrever que não seria sensato tomar aqueles resultados como válidos** |

**A regra: refazer sempre a conta.**

`[I]` **E o último caso do Branco é a versão mais instrutiva.** Reconhecer por escrito que um número
não transfere para outro regime, e transferi-lo mesmo assim, é a mesma classe de erro que este
projeto apanhou na cadeia energética do João. **Não é descuido aritmético; é encadeamento sem
verificação de domínio de validade**, e é o mais difícil de detetar por revisão.

---

# PARTE J — Itens em aberto

| # | Item | Custo | Estado |
|---|---|---|---|
| 1 | Acesso à bancada do DEEC em outubro | um mail à Sónia Pinto | por perguntar |
| 2 | Fonte simuladora de PV e analisador de resposta em frequência | mesmo mail | por perguntar |
| ~~3~~ | ~~Quantas fileiras de células ao longo da corda?~~ | — | **fechado 20 ago: ver abaixo** |
| 4 | Artigo Marta & Gamboa, caracterização da C60 | leitura | por ler |
| 5 | Modelo Simulink do Baião existe e está acessível? | pergunta | por perguntar |
| ~~6~~ | ~~Confirmar que ninguém no LEEUAV reprojetou o MPPT~~ | — | **fechado 20 ago: lista do Marta, Parte G** |
| 7 | Verificar se os artefactos do `kc` afetam a conclusão D.4 | leitura atenta do cap. 5 | reserva declarada |
| ~~8~~ | ~~Confirmar as datas da Parte G contra o Fénix~~ | — | **feito 20 ago: as onze confirmadas** |
| **8b** | **Passar ao João o Gonçalo Oliveira 2021 e o David Alexandre 2019** | uma mensagem | precedente da coluna dele |
| **10** | **Confirmar seis valores do `kc` na Figura 5.2** | abrir o PDF | **sustenta a Parte D.3** |
| **11** | **Abrir o Ferreira 2014: 88.84% e 17.6%** | uma leitura | **sustenta o argumento das incertezas** |
| 9 | Lista de orientação da Moutinho, e sucessor do Novoa | duas pesquisas | reforça a Parte G |

## J.1 O item 3, fechado a 20 de agosto

`[F]` **A asa é a da AtlantikSolar, que voou com 88 células SunPower no voo de 81.5 horas
contínuas. Este projeto usa 84 — quatro a menos do que uma disposição demonstrada em voo.**

`[I]` **Qual célula, exatamente, é ponto em aberto.** O Parada (2016, §1.4) descreve o AS-2 como
*"5.6 m wingspan T-tail tractor with 88 SunPower **C60** cells (up to 22.8% efficiency)"* — ou seja,
a célula **idêntica** à deste projeto. Outras fontes dizem **E60**. As duas são da família de 125 mm
pseudo-quadrada da SunPower e o argumento aguenta em qualquer dos casos, mas se for C60 o
paralelo é direto e vale mais no relatório. **Confirmar contra Oettershagen et al. antes de citar.**

A premissa de packing é portanto **conservadora face a um avião real**, não otimista. O comentário
do `params.py` que falava de "86% de uma asa de 1.5 m²" era uma afirmação órfã: nenhuma área de asa
está definida em lado nenhum e nada no modelo lê uma. Foi substituído pela proveniência.

**Vale na mesma saber o que a premissa pesa.** Sensibilidade medida a 20 de agosto: baixar o array
para 1.125 m², ou seja 75% como no Saloio, custa **471 Wh** sobre a janela e vira **2016 e 2017 de
persistente para não persistente**. São o dobro da maior incerteza de modelo declarada, 239 Wh.

`[I]` **E o mesmo achado reenquadra a conclusão de missão.** A AtlantikSolar foi projetada para
autonomia perpétua a 45°N numa janela de quatro meses centrada em 21 de junho, com consumo noturno
em ar calmo de 35 a 46 W — a carga deste projeto são 45. **Todos os dias do varrimento dentro dessa
janela fecham; o primeiro que está fora, o dia 258, falha.**

O défice de setembro não é do conversor, nem do packing, nem das células. **É a janela de incêndios
ser deliberadamente mais exigente do que aquela para que a plataforma foi desenhada** — e isso é
uma conclusão de engenharia, não uma desculpa.

---

# PARTE K — Estado de verificação, a 20 de agosto de 2026

Este guia foi escrito a partir de leitura, e a 20 de agosto uma parte dele foi conferida contra os
originais. **A distinção interessa: o que não está nesta tabela não foi verificado, foi lido.**

## K.1 Confirmado contra o original

| Afirmação | Fonte conferida |
|---|---|
| 7.5 h em março, ~10 h em setembro | resumo e resumo alargado, Parada |
| **O requisito não especifica o equinócio** | Parada, cap. 2: *"in the equinox (21 March or 21 September)"* |
| **O critério de convergência** | Parada, resumo alargado §6, textualmente |
| 7h34 com duas baterias, 9h58 em setembro | resumo alargado §6 |
| A terceira bateria não armazena solar | resumo alargado §6 |
| **A explicação geométrica errada** | resumo alargado §6, textualmente |
| Genasun GV-10, 140 W de saída | Parada §3.2.3 (variante `-Li-12.5V`) |
| `η_camber` 90%, `η_MPPT` 92% assumidos | Parada, resumo alargado, Tabela 3 |
| Pampilhosa da Serra, 1300 m | Tabela 5.4 e Figura 5.2 |
| Figura 5.2 é a matriz do `kc` | lista de figuras |
| Lista de orientação do Marta | página do Fénix, integral |
| AtlantikSolar: 88 células, 6.8 kg, 81.5 h | Parada §1.4 |
| **Célula E60, e não C60** | **Oettershagen, arXiv:1703.07385**, §2.2 e bibliografia |
| **Área de módulos 1.350 m²** | Oettershagen, Tabela 1 |
| **ΔT ≈ 12 K medido em voo** | Oettershagen, eq. (10) |
| **MPPT a 97% máx., 70% com pouca luz** | Oettershagen, §2.3 |
| **Athayde, *Robotics* 13(3):51, DOI e data** | registo do artigo, MDPI |
| **Segundo artigo: *Actuators* 13(6):225** | perfil do autor, MDPI |

## K.2 Refeito de forma independente

| Conta | Resultado |
|---|---|
| Fator de excentricidade, eq. 5.8 | março ganha **1.43%**; bate com o 1.4% escrito |
| `η_panels × η_camber × η_MPPT` | **16.56%**, e a tese imprime 16.7% |
| Área do array, `84 × 0.015333` | **1.288 m²**; bate com o `params.py` |

## K.3 Corrigido nesta revisão

| O que estava errado | Correção |
|---|---|
| "a hora de início foi **antecipada**" | o original diz `delayed`; mecanismo ambíguo na fonte, confiança revista em baixa |
| "88 células **E60**" | o Parada diz **C60**; fontes divergem, incerteza declarada |
| "o **mesmo** Genasun" | mesmo modelo, variantes de tensão diferentes |
| tabela da Parte G apresentada como lista completa | é um extrato de ~55 dissertações; rotulado |
| fio de otimização de trajetória omitido | Parte G.2, nova, e interessa ao João |

## K.4 Por verificar, e o que isso custa

| O que | Onde vive | Consequência se estiver errado |
|---|---|---|
| **Os valores do `kc`** da Figura 5.2 | cap. 5, não extraível | **cai a Parte D.3**, que é a causa verdadeira |
| Horas de cruzeiro, 10:49–18:23 e 8:28–18:26 | Tabela 5.4 | cai a assinatura das manhãs |
| Os 89.22 Wh de excedente | cap. 5 | detalhe da D.4, já com confiança baixa |
| Os artefactos de `kc > 1` | Figura 5.2 | cai a reserva metodológica D.5 |
| Declinação de 0.24° e 0.02° | eq. 5.3 | irrelevante; a excentricidade decide |
| **88.84% medido e 17.6% medido** | Ferreira 2014 | **cai o argumento das incertezas** no guia de bancada |

`[F]` **O Ferreira 2014 não foi possível abrir.** O `downloadFile` do Fénix não é acessível por esta
via, e a tese não está indexada fora dele. **Tem de ser aberta à mão.**

`[F]` **O extractor de PDF corta o documento principal do Parada no capítulo 3**, e não chega ao
capítulo 5. O Ferreira 2014 não foi aberto de todo.

`[I]` **A Parte D.3 é a peça mais exposta.** O argumento de que a causa é meteorológica assenta em
seis pares de valores lidos de uma figura, e nenhum deles foi conferido. A conclusão de que a
explicação geométrica está errada **não depende disso** — essa está fechada pela excentricidade
refeita — mas a atribuição positiva ao `kc` depende. **Abre a Figura 5.2 e confirma seis números
antes de a citares no relatório.**

`[I]` **E o Ferreira é o mais barato de fechar com maior retorno.** Os 88.84% medidos contra os 92%
assumidos são citados no guia de bancada como a razão pela qual se declaram incertezas. É um
argumento sobre método, e um argumento sobre método com um número não verificado é frágil de uma
maneira particularmente má.

## Se só memorizares cinco coisas

1. **O Parada declarou-se convergido escolhendo o equinócio favorável**, porque o requisito não
   especificava qual. É a melhor citação do projeto e sustenta a reformulação inteira.
2. **Os 33% de variação de autonomia dele são meteorológicos, não geométricos**, e a tese atribui
   mal a causa. A geometria até favorece março em 1.4%.
3. **O programa de UAV solar do IST comprou o MPPT.** Genasun de 140 W, 88.84% medido, num programa
   com teses dedicadas a cinco outros subsistemas. É a lacuna que este projeto ocupa.
4. **O `η_camber` expõe um eixo que o modelo de sombreamento não trata.** Não é lock-up, é um
   derate no orçamento energético, e decide-se com uma pergunta geométrica, não com simulação.
5. **Uma tese não é fonte técnica.** Três lidas, três com erros aritméticos. Serve como precedente,
   como mapa de equipamento, e como calibração de âmbito.
