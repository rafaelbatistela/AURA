# Mini AURA para pendrive

Versão portátil para Windows x64: chat local com o modelo Qwen2.5 1.5B, sem Ollama instalado no computador e sem conexão à internet depois da preparação.

## Preparação inicial

1. Copie a pasta `mini-aura` para um pendrive com pelo menos 2 GB livres (exFAT recomendado).
2. No computador com internet, dê dois cliques em **Preparar Mini AURA.bat** e aguarde o download do motor, do Python portátil e do modelo.
3. Ejete o pendrive com segurança. Depois, em qualquer computador Windows x64 compatível, dê dois cliques em **Iniciar Mini AURA.bat**. Não é necessário instalar Ollama nem Python.

Depois da preparação, a Mini AURA funciona sem internet. A pesquisa web não está incluída. As conversas ficam em `data\history.json` e acompanham o pendrive; esse arquivo não é criptografado, então mantenha o USB protegido e não o deixe conectado a computadores não confiáveis. O modelo e o motor ficam em `payload`, que não é enviado ao GitHub; quem clonar o código pode executar **Preparar Mini AURA.bat** para baixá-los.

O tamanho total permanece abaixo de 5 GB: o modelo de 1,5B ocupa aproximadamente 1 GB e o restante contém o motor e o Python portátil. A velocidade depende do computador; use um computador Windows 64-bit com pelo menos 4 GB de RAM. A qualidade é menor do que em modelos maiores.

O modelo oficial Qwen2.5 1.5B Instruct GGUF é obtido de [Qwen no Hugging Face](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF); o motor é obtido das [versões do llama.cpp](https://github.com/ggml-org/llama.cpp/releases/). Confira as licenças dos componentes antes de redistribuir os arquivos baixados.
