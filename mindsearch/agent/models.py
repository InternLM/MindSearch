import json
import os
import time
import traceback
import warnings

import requests
from dotenv import load_dotenv
from lagent.llms import (
    GPTAPI,
    INTERNLM2_META,
    HFTransformerCasualLM,
    LMDeployClient,
    LMDeployServer,
)


class MiniMaxAPI(GPTAPI):
    """GPTAPI subclass for MiniMax's OpenAI-compatible API.

    MiniMax models use a standard OpenAI-compatible chat completions format.
    This subclass extends GPTAPI to handle MiniMax model types that are not
    recognized by the base class's model routing logic.
    """

    def generate_request_data(self, model_type, messages, gen_params,
                              json_mode=False):
        gen_params = gen_params.copy()
        max_tokens = min(gen_params.pop('max_new_tokens'), 4096)
        if max_tokens <= 0:
            return '', ''
        header = {'content-type': 'application/json'}
        gen_params['max_tokens'] = max_tokens
        if 'stop_words' in gen_params:
            gen_params['stop'] = gen_params.pop('stop_words')
        gen_params.pop('repetition_penalty', None)
        if 'top_k' in gen_params:
            warnings.warn(
                '`top_k` parameter is not supported by MiniMax API.',
                DeprecationWarning)
            gen_params.pop('top_k')
        gen_params.pop('skip_special_tokens', None)
        gen_params.pop('session_id', None)
        data = {
            'model': model_type,
            'messages': messages,
            'n': 1,
            **gen_params,
        }
        if json_mode:
            data['response_format'] = {'type': 'json_object'}
        return header, data

    def _stream_chat(self, messages, **gen_params):
        """Override to fix finish_reason handling for MiniMax streaming.

        MiniMax streaming chunks may omit ``finish_reason`` in non-final
        chunks (standard OpenAI SSE behaviour), but the base class assumes
        the key is always present.
        """

        def streaming(raw_response):
            for chunk in raw_response.iter_lines(
                    chunk_size=8192, decode_unicode=False, delimiter=b'\n'):
                if chunk:
                    decoded = chunk.decode('utf-8')
                    if decoded.startswith('data: [DONE]'):
                        return
                    if decoded[:5] == 'data:':
                        decoded = decoded[5:].lstrip()
                    else:
                        continue
                    try:
                        response = json.loads(decoded)
                        choice = response['choices'][0]
                        if choice.get('finish_reason') == 'stop':
                            return
                        yield choice.get('delta', {}).get('content', '')
                    except Exception as exc:
                        msg = (f'response {decoded} lead to exception '
                               f'of {str(exc)}')
                        self.logger.error(msg)
                        raise Exception(msg) from exc

        assert isinstance(messages, list)
        header, data = self.generate_request_data(
            model_type=self.model_type,
            messages=messages,
            gen_params=gen_params,
            json_mode=self.json_mode)

        max_num_retries, errmsg = 0, ''
        while max_num_retries < self.retry:
            if len(self.invalid_keys) == len(self.keys):
                raise RuntimeError('All keys have insufficient quota.')
            while True:
                self.key_ctr += 1
                if self.key_ctr == len(self.keys):
                    self.key_ctr = 0
                if self.keys[self.key_ctr] not in self.invalid_keys:
                    break
            key = self.keys[self.key_ctr]
            header['Authorization'] = f'Bearer {key}'
            response = dict()
            try:
                raw_response = requests.post(
                    self.url,
                    headers=header,
                    data=json.dumps(data),
                    proxies=self.proxies,
                    stream=True)
                return streaming(raw_response)
            except requests.ConnectionError:
                errmsg = 'Got connection error ' + str(
                    traceback.format_exc())
                self.logger.error(errmsg)
                continue
            except KeyError:
                if 'error' in response:
                    if response['error']['code'] == 'rate_limit_exceeded':
                        time.sleep(1)
                        continue
                    elif response['error']['code'] == 'insufficient_quota':
                        self.invalid_keys.add(key)
                        self.logger.warn(
                            f'insufficient_quota key: {key}')
                        continue
                    errmsg = ('Find error message in response: '
                              + str(response['error']))
                    self.logger.error(errmsg)
            except Exception as error:
                errmsg = str(error) + '\n' + str(
                    traceback.format_exc())
                self.logger.error(errmsg)
            max_num_retries += 1
        raise RuntimeError(
            'Calling OpenAI failed after retrying for '
            f'{max_num_retries} times. Check the logs for '
            f'details. errmsg: {errmsg}')

internlm_server = dict(
    type=LMDeployServer,
    path="internlm/internlm2_5-7b-chat",
    model_name="internlm2_5-7b-chat",
    meta_template=INTERNLM2_META,
    top_p=0.8,
    top_k=1,
    temperature=0,
    max_new_tokens=8192,
    repetition_penalty=1.02,
    stop_words=["<|im_end|>"],
)

internlm_client = dict(
    type=LMDeployClient,
    model_name="internlm2_5-7b-chat",
    url="http://127.0.0.1:23333",
    meta_template=INTERNLM2_META,
    top_p=0.8,
    top_k=1,
    temperature=0,
    max_new_tokens=8192,
    repetition_penalty=1.02,
    stop_words=["<|im_end|>"],
)

internlm_hf = dict(
    type=HFTransformerCasualLM,
    path="internlm/internlm2_5-7b-chat",
    meta_template=INTERNLM2_META,
    top_p=0.8,
    top_k=None,
    temperature=1e-6,
    max_new_tokens=8192,
    repetition_penalty=1.02,
    stop_words=["<|im_end|>"],
)
# openai_api_base needs to fill in the complete chat api address, such as: https://api.openai.com/v1/chat/completions
gpt4 = dict(
    type=GPTAPI,
    model_type="gpt-4-turbo",
    key=os.environ.get("OPENAI_API_KEY", "YOUR OPENAI API KEY"),
    api_base=os.environ.get("OPENAI_API_BASE",
                            "https://api.openai.com/v1/chat/completions"),
)

url = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
qwen = dict(
    type=GPTAPI,
    model_type="qwen-max-longcontext",
    key=os.environ.get("QWEN_API_KEY", "YOUR QWEN API KEY"),
    api_base=url,
    meta_template=[
        dict(role="system", api_role="system"),
        dict(role="user", api_role="user"),
        dict(role="assistant", api_role="assistant"),
        dict(role="environment", api_role="system"),
    ],
    top_p=0.8,
    top_k=1,
    temperature=0,
    max_new_tokens=4096,
    repetition_penalty=1.02,
    stop_words=["<|im_end|>"],
)

internlm_silicon = dict(
    type=GPTAPI,
    model_type="internlm/internlm2_5-7b-chat",
    key=os.environ.get("SILICON_API_KEY", "YOUR SILICON API KEY"),
    api_base="https://api.siliconflow.cn/v1/chat/completions",
    meta_template=[
        dict(role="system", api_role="system"),
        dict(role="user", api_role="user"),
        dict(role="assistant", api_role="assistant"),
        dict(role="environment", api_role="system"),
    ],
    top_p=0.8,
    top_k=1,
    temperature=0,
    max_new_tokens=8192,
    repetition_penalty=1.02,
    stop_words=["<|im_end|>"],
)

# MiniMax Cloud API (OpenAI-compatible)
# Get your API key from https://platform.minimaxi.com/
minimax = dict(
    type=MiniMaxAPI,
    model_type=os.environ.get("MINIMAX_MODEL", "MiniMax-M1"),
    key=os.environ.get("MINIMAX_API_KEY", "YOUR MINIMAX API KEY"),
    api_base="https://api.minimax.io/v1/chat/completions",
    meta_template=[
        dict(role="system", api_role="system"),
        dict(role="user", api_role="user"),
        dict(role="assistant", api_role="assistant"),
        dict(role="environment", api_role="system"),
    ],
    top_p=0.8,
    temperature=0.01,
    max_new_tokens=8192,
)
