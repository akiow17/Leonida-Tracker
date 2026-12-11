<p align="center">
  <img src="docs/imagens/01-capa.png" alt="Leonida Tracker: mapa de colecionáveis com GPS ao vivo" width="100%">
</p>

<p align="center">
  <a href="https://github.com/akiow17/Leonida-Tracker/releases/latest"><b>⬇️ Baixar a versão mais recente</b></a>
  &nbsp;·&nbsp; Windows 10/11 &nbsp;·&nbsp; Gratuito
</p>

# Leonida Tracker

Mapa de colecionáveis para **GTA VI (LARP)** que mostra **onde você está no jogo em tempo real** e guarda tudo o que você já coletou.
Abre numa janela própria, sem navegador nem telas pretas, e funciona até sem internet.

## Funções

| | |
|---|---|
| 🗺️ **Mapa completo** | 10.254 pontos em 99 categorias: flamingos, dobrões, cartas, cofres, revistas, meteoritos e muito mais. |
| 📍 **GPS automático** | Sua posição aparece no mapa sozinha, sem configurar nada. Se o GPS se perder (carregamento, respawn), ele se reencontra sozinho. |
| ⌨️ **Marque com F3** | Chegou num colecionável? Aperte **F3** no jogo. Um bipe confirma e o item fica verde. Errou? Tem "Desfazer" por 15 segundos. |
| 🧭 **Minimapa flutuante** | Uma janelinha por cima do jogo mostra você e os itens em volta. Os cliques passam direto para o jogo. |
| 🔎 **Busca** | Digite "carta", "flamingo" ou "cofre" e ache qualquer ponto do mapa. |
| 📊 **Progresso** | Concluídos, restantes e porcentagem, no total ou por categoria. |
| 🌗 **Mapa noturno ou diurno** | Dois estilos de mapa, com as imagens guardadas no seu PC. |
| 🌐 **Português, English, Español** | Escolha o idioma no canto superior direito. Na primeira vez, abre no idioma do Windows. |
| 🔄 **Atualização automática** | Quando sai versão nova, o botão fica verde. Um clique e o Tracker baixa, atualiza e reabre sozinho, sem mexer nas suas marcações. |
| 💾 **Seu progresso fica salvo** | As marcações ficam no seu computador, com cópia de segurança antes de qualquer "Recomeçar do zero". |

---

<p align="center"><img src="docs/imagens/02-painel.png" alt="Tela principal com busca, categorias, progresso, GPS e ferramentas" width="100%"></p>

1. **Busca:** ache qualquer colecionável pelo nome.
2. **Categorias:** ligue só o que você quer ver no mapa.
3. **Progresso:** quanto falta, em números e em porcentagem.
4. **GPS ao vivo:** sua posição, com "Seguir jogador" e "Minha localização". Se o seu jogo usa outro executável, troque o nome ali mesmo.
5. **Ferramentas:** zoom, mapa noturno/diurno e os controles do minimapa.
6. **Atualizações:** procura versão nova no GitHub.

---

<p align="center"><img src="docs/imagens/03-marcar-f3.png" alt="Marcando um colecionável com a tecla F3" width="100%"></p>

### Como marcar um colecionável

1. **Chegue perto.** A menos de 50 m, o mapa abre o item sozinho e mostra a distância.
2. **Confira** na tela se é aquele mesmo.
3. **Aperte F3.** Um bipe confirma e o item fica verde (ou some, com "Ocultar concluídos").

Também dá para clicar no ponto e usar **Marcar manualmente**.
Para usar outra tecla, crie o arquivo `Dados\config.json` com `{"tecla": "F8"}` (vale de F1 a F12).

---

<p align="center"><img src="docs/imagens/05-minimapa.png" alt="Minimapa flutuante por cima do jogo" width="100%"></p>

### Minimapa

Clique em **Minimapa** na barra do mapa. Aparece uma janelinha no canto da tela com você (ponto azul) e os colecionáveis por perto.

- **Transp.** deixa o minimapa mais transparente (0% a 80%).
- **Zoom** aproxima ou afasta.
- **Coletados** aparecem em verde ou somem, como você preferir.

Tudo muda na hora, sem reabrir. O jogo precisa estar em **janela sem borda**, porque em tela cheia exclusiva nenhuma janela aparece por cima.

---

<p align="center"><img src="docs/imagens/04-dia-noite.png" alt="Comparação entre mapa noturno e diurno" width="100%"></p>

## Instalação

1. Baixe o **`Leonida Tracker <versão> - Instalador.zip`** em [Releases](https://github.com/akiow17/Leonida-Tracker/releases/latest).
2. Extraia o zip e abra **`Instalar Leonida Tracker.bat`**.
3. Pronto. O instalador:
   - coloca o programa em `AppData\Local\Programs\Leonida Tracker`;
   - instala o Python, se faltar;
   - cria os atalhos na Área de Trabalho e no Menu Iniciar.

Para abrir, use o atalho **Leonida Tracker**. Para desinstalar, vá em *Configurações → Aplicativos*.

## Atualizar

Não precisa baixar de novo. Quando sai uma versão nova, o botão no topo do mapa fica verde: **"Atualizar para vX"**.
Clique, veja o que mudou e confirme. Suas marcações e configurações não são alteradas.

## Problemas?

Os arquivos `Dados\tracker.log` e `Dados\minimapa.log` explicam o que aconteceu.
Abra uma [issue](https://github.com/akiow17/Leonida-Tracker/issues) e anexe esses arquivos.

## Créditos

- Mapa: [Open GTA 6 Map](https://github.com/fbritoferreira/gta6) (CC BY 4.0)
- Dados dos pontos: [GTA6Help](https://gta6help.com/map/data/), [GTAVIMap](https://jeanropke.github.io/GTAVIMap/) e GTADB
- Ícones: [Lucide](https://lucide.dev) (ISC)

Detalhes em `Interno\Documentacao\ICONES-CREDITOS.txt`.

> Projeto de fã, sem relação com a Rockstar Games ou a Take-Two Interactive. GTA e Grand Theft Auto são marcas das respectivas empresas.
