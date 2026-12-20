"""Isolated probes, called with the exact Python used by each runtime. No network."""
import os,sys,json,importlib.util
from pathlib import Path

def probe(kind):
    if kind=='front':
        import torch, safetensors.torch
        if importlib.util.find_spec('transformers') is None:
            return {'reason':'缺少 transformers'}
        if '--full' in sys.argv:
            from transformers import BertTokenizerFast,ErnieConfig,ErnieModel
        data={'cpu':True,'cuda':False}
        try:
            if torch.cuda.is_available():
                free,total=torch.cuda.mem_get_info(0)
                data.update(name=torch.cuda.get_device_name(0),free=free//1048576,total=total//1048576)
                if data['free']>=5120:
                    # Verify a kernel launch, not just that a driver is registered.
                    val=torch.ones(1,device='cuda:0').sum().item()
                    data['cuda']=(val==1)
        except Exception as e:
            data['reason']=type(e).__name__
        return data
    ort_dir,model=sys.argv[2:4]
    gpu=kind=='gpu'
    if gpu:
        sys.path.insert(0,ort_dir)
    lib=Path(sys.prefix)/'Lib/site-packages/torch/lib'
    if lib.is_dir():
        dll=os.add_dll_directory(str(lib))
        os.environ['PATH']=str(lib)+os.pathsep+os.environ['PATH']
    import onnxruntime as ort,ctranslate2 as ct
    for package in ('faster_whisper','transformers','av','numpy'):
        if importlib.util.find_spec(package) is None:
            return {'ok':False,'reason':'缺少 '+package}
    if '--full' in sys.argv:
        from faster_whisper import WhisperModel
        from faster_whisper.audio import decode_audio
        from transformers import WhisperFeatureExtractor
    target='cuda' if gpu else 'cpu'
    if gpu and not ct.get_cuda_device_count():
        return {'ok':False,'reason':'CTranslate2 未发现 CUDA 设备'}
    types=sorted(ct.get_supported_compute_types(target))
    need={'bfloat16'} if gpu else {'float32','int8'}
    if not need.issubset(types):
        return {'ok':False,'types':types,'reason':'设备不支持所需精度 '+','.join(sorted(need))}
    ep='CUDAExecutionProvider' if gpu else 'CPUExecutionProvider'
    if ep not in ort.get_available_providers():
        return {'ok':False,'reason':'ONNX Runtime 缺少 '+ep}
    opts=ort.SessionOptions()
    opts.log_severity_level=3
    opts.intra_op_num_threads=1
    opts.inter_op_num_threads=1
    session=ort.InferenceSession(model,sess_options=opts,providers=[ep])
    actual=session.get_providers()[0]
    if actual!=ep:
        return {'ok':False,'reason':'VAD 实际运行后端不匹配：'+actual}
    return {'ok':True,'types':types,'provider':actual,'ct2':ct.__version__,'ort':ort.__version__}

if __name__=='__main__':
    try:
        result=probe(sys.argv[1])
    except Exception as exc:
        result={'ok':False,'reason':type(exc).__name__+': '+str(exc).splitlines()[0][:240]}
    print('RESULT:'+json.dumps(result,ensure_ascii=True))
