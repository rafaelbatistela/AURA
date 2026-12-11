# AURA

Assistente local em português, com chat no navegador, personalidade editável, histórico salvo no computador e pesquisa opcional na web. A geração de respostas usa o Ollama; pesquisa web usa DuckDuckGo.

## Iniciar

1. Abra o Ollama e confirme que o modelo está instalado (`ollama list`).
2. Dê dois cliques em **Iniciar AURA.bat**. É necessário Python 3 no Windows.
3. O inicializador abre a interface no navegador e mantém o servidor local sem abrir uma janela de terminal.

Se a conversa informar que o modelo não está instalado, abra o Terminal do Windows e execute `ollama pull qwen2.5:1.5b`. Esse é o modelo padrão da AURA quando nenhum outro está instalado. O download tem cerca de 986 MB e vai para a pasta configurada em `OLLAMA_MODELS`.

O servidor aceita conexões apenas do próprio computador. Na primeira abertura, crie uma conta com usuário, e-mail e senha (mínimo de 10 caracteres). Cada pessoa pode criar a própria conta e terá chats separados. As conversas são cifradas com AES-GCM; a senha protege a chave do cofre, e uma chave de recuperação local permite redefinir a senha por e-mail sem perder os chats. A senha não é armazenada. As sessões terminam quando você sai ou fecha o servidor.

## Organização dos arquivos

- `src`: código Python do servidor e integrações.
- `web`: interface e manual em HTML.
- `data`: contas, conversas cifradas, chave local e logs; não compartilhe esta pasta.
- `models`: armazenamento local configurado para o Ollama.
- `mini-aura`: versão portátil independente, com instruções próprias.
- `Iniciar AURA.bat`: verifica Python e dependências, inicia o servidor e abre a interface.
- `requirements.txt`: dependências Python da AURA principal.

O arquivo `data\recovery.key` é necessário para redefinir senhas e manter os chats. Faça backup da pasta `data` inteira e guarde-o em local protegido; sem essa chave, a recuperação por e-mail não consegue abrir os cofres. Quem tiver acesso aos arquivos locais da AURA também poderá usar essa chave para recuperar os cofres. A senha de cada conta ainda protege o cofre quando os arquivos são copiados sem a chave local. O e-mail e os dados de autenticação ficam em `data\users.json`; o conteúdo dos chats permanece cifrado em `data\vaults`. A AURA não envia e-mails até você configurar SMTP.

Para ativar a recuperação por e-mail, crie um arquivo `.env` na pasta do projeto (ele já está excluído do Git) e preencha com os dados SMTP do seu provedor:

```text
AURA_SMTP_HOST=smtp.seu-provedor.com
AURA_SMTP_PORT=587
AURA_SMTP_USER=seu-email@exemplo.com
AURA_SMTP_PASSWORD=senha-de-aplicativo-do-provedor
AURA_SMTP_FROM=seu-email@exemplo.com
# Opcional: o inicializador detecta a porta local usada pela AURA.
# AURA_PUBLIC_URL=http://127.0.0.1:8765
```

Use a senha de aplicativo recomendada pelo provedor, quando disponível. A porta 587 usa STARTTLS; a porta 465 usa TLS direto. Reinicie a AURA após configurar. O link expira em 20 minutos e deve ser aberto no computador onde a AURA está rodando.

A versão anterior guardava um histórico único sem criptografia. Ao criar a primeira conta, a AURA tenta migrá-lo para o cofre dessa conta e apagar os arquivos antigos. Faça backup da pasta `data` antes da primeira atualização caso queira preservar uma cópia. Contas antigas recebem a solicitação de e-mail de recuperação no próximo login.

Se a pesquisa web estiver ligada, a pergunta é enviada ao DuckDuckGo; fontes retornadas são mostradas abaixo da resposta. Desligue a pesquisa para manter perguntas fora do serviço de busca.

## Acesso a arquivos

Na aba **Arquivos**, autorize uma pasta para listar e ler arquivos de texto UTF-8 de até 1 MB. Você pode compartilhar um arquivo selecionado com o modelo local ou editar e salvar com confirmação. Ao substituir um arquivo existente, a AURA guarda uma cópia em data/file_backups. O acesso à pasta vale durante a sessão e pode ser revogado.

## Conectar Google Calendar e Outlook

Na aba **Agenda**, conecte uma ou ambas as contas. Os tokens de acesso ficam no cofre cifrado da conta AURA. A conexão consulta a agenda principal; você pode compartilhar um período explicitamente com o modelo local, pedir que a AURA prepare um evento em linguagem natural e revisar os campos antes de criar ou editar. Cada gravação exige confirmação na interface. Para desconectar, use o botão da agenda correspondente.

Cada instalação precisa registrar seus próprios clientes OAuth; não compartilhe nem adicione estes valores ao repositório. Adicione as configurações a `.env` e reinicie a AURA:

```text
AURA_GOOGLE_CLIENT_ID=seu-id-de-cliente.apps.googleusercontent.com
AURA_GOOGLE_CLIENT_SECRET=seu-segredo-de-cliente
AURA_MICROSOFT_CLIENT_ID=seu-id-de-aplicativo
```

**Google Calendar:** no Google Cloud, habilite a Google Calendar API, configure o app OAuth para uso pessoal/teste e crie um cliente OAuth do tipo **Desktop app**. Copie o ID e o segredo. Para teste pessoal, adicione sua conta como usuária de teste quando solicitado. O escopo pedido é limitado a eventos em calendários que você possui. Em projetos Google no modo de teste, a autorização pode expirar após sete dias; nesse caso, desconecte e conecte novamente.

**Outlook/Microsoft 365:** no Microsoft Entra, registre um aplicativo para contas pessoais e organizacionais, adicione a plataforma **Mobile and desktop applications** com o redirecionamento `http://localhost`, e habilite **Allow public client flows**. Em **API permissions**, adicione Microsoft Graph **Calendars.ReadWrite (Delegated)**. Use o ID do aplicativo no `.env`; não crie um segredo para o cliente público.

Na AURA, clique em **Conectar Google** ou **Conectar Outlook** e siga o link para autorizar. A AURA não inclui uma ação para excluir compromissos, mesmo que a permissão delegada da Microsoft também tecnicamente permita essa operação.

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

Na aba **Personalização**, escolha o tema e a cor de destaque, ajuste as regras de comportamento e guarde preferências na memória da AURA. As sugestões rápidas ajudam a preencher as regras. As configurações são salvas no cofre cifrado da conta. Abra **Manual da AURA** nessa aba para ver as instruções de uso. O seletor mostra os modelos instalados no Ollama. A dependência de criptografia é instalada pelo inicializador na primeira execução.

### Recuperação local de senha para testes

Se não quiser configurar SMTP, adicione `AURA_RESET_MODE=console` ao `.env` e reinicie a AURA. Ao usar **Esqueci a senha**, um link temporário será exibido no terminal local onde o servidor está rodando. Ele expira em 20 minutos; não compartilhe o link.
