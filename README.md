# AURA

Assistente local em português, com chat no navegador, personalidade editável, histórico salvo no computador e pesquisa opcional na web. A geração de respostas usa o Ollama; pesquisa web usa DuckDuckGo.

## Iniciar

1. Abra o Ollama e confirme que o modelo está instalado (`ollama list`).
2. Dê dois cliques em **Iniciar AURA.bat**. É necessário Python 3 no Windows.
3. Abra [http://127.0.0.1:8765](http://127.0.0.1:8765) no navegador.

O servidor aceita conexões apenas do próprio computador. Na primeira abertura, crie uma conta com usuário e senha (mínimo de 10 caracteres). Depois, cada pessoa pode criar a própria conta nesse computador e terá chats separados. A senha não é armazenada: ela deriva uma chave que cifra o cofre de conversas e preferências de cada conta com AES-GCM. Sem a senha, o cofre não pode ser aberto; se ela for esquecida, os dados daquela conta não poderão ser recuperados. As sessões terminam quando você sai ou fecha o servidor.

As contas ficam em `data\users.json` (salt e verificador cifrado); os dados de cada usuário ficam cifrados em `data\vaults`. A versão anterior guardava um histórico único sem criptografia: ao criar a primeira conta, a AURA tenta migrá-lo para o cofre dessa conta e apagar os arquivos antigos. Faça um backup da pasta `data` antes da primeira atualização caso queira preservar uma cópia.

Se a pesquisa web estiver ligada, a pergunta é enviada ao DuckDuckGo; fontes retornadas são mostradas abaixo da resposta. Desligue a pesquisa para manter perguntas fora do serviço de busca.

## Guardar modelos no disco D:

O Ollama foi instalado antes da definição da variável `OLLAMA_MODELS`, então a instalação que já está rodando pode continuar usando o caminho padrão. Para mudar o armazenamento de modelos:

1. Feche o Ollama pelo ícone dele na área de notificação do Windows.
2. No PowerShell, execute:

   ```powershell
   [Environment]::SetEnvironmentVariable("OLLAMA_MODELS", "D:\Projetos\AURA\models", "User")
   ```

3. Inicie o Ollama novamente e baixe o modelo desejado. Confira com `ollama list` e veja o conteúdo de `D:\Projetos\AURA\models`.

Isso afeta downloads futuros. Para mover um modelo já baixado, configure primeiro o caminho, reinicie o Ollama e baixe-o novamente no novo local; depois confira que ele abre antes de apagar a cópia antiga.

## Personalização

Edite o campo **Como a AURA deve agir** na interface e salve. O seletor mostra os modelos instalados no Ollama. A dependência de criptografia é instalada pelo inicializador na primeira execução.
