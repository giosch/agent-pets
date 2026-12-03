"""Native launchd demand, idle exit and bounded pre-interpreter-failure proof."""
import json
import os
import platform
from pathlib import Path
import subprocess
import sys
import time

from agent_pets_habitat import demand,gift_install as gift
from agent_pets_habitat.adapters import Signal
from agent_pets_habitat.desktop import control
from agent_pets_habitat.inbox import enqueue,pending
from agent_pets_habitat.installation import atomic as replace
from agent_pets_habitat import mac_preflight as pre

architecture=platform.machine()
if os.environ.get('AGENT_PETS_CI_NON_TARGET')=='1':
    # Test launchd semantics on available Intel runners; never label this ARM proof.
    from unittest.mock import patch
    target_check=pre.supported
    def semantic_supported():
        with patch.object(pre.platform,'machine',return_value='arm64'):return target_check()
    pre.supported=semantic_supported


def wait(predicate,seconds=25):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        value=predicate()
        if value:return value
        time.sleep(.25)
    raise RuntimeError('Demand CI condition did not arrive')


def invoke(action):
    from unittest.mock import patch
    from agent_pets_habitat.cli import main
    with patch.object(sys,'argv',['agent-pets',action]):main()


report={'hardware_and_tcc':'not tested on CI','architecture':architecture,'target_architecture':architecture=='arm64'}
directory=gift.profile();root=gift.install_root()
os.environ['CODEX_HOME']=str(Path.cwd()/'demand-ci-profiles/codex')
os.environ['CLAUDE_CONFIG_DIR']=str(Path.cwd()/'demand-ci-profiles/claude')
try:
    settings=gift.setup(no_open=True)
    info=gift.verified_worker(directory,settings)
    runtime=demand.read(directory/'runtime.json')
    report.update(installed_python=runtime['python'],gui_epoch=runtime['epoch'],launchd_pid_verified=True)
    # Use the actual installed runtime, whose native libraries are pinned. The
    # bootstrap tool environment deliberately has no Bluetooth dependencies.
    subprocess.run([runtime['python'],str(Path(__file__).with_name('smoke_hid_lifecycle.py'))],check=True,timeout=140)
    assert json.loads(Path('hid-lifecycle-ci.json').read_text())['natural_exit_after_executor_teardown']
    report['hid_natural_exit_after_executor_teardown']=True
    group=subprocess.run(['/bin/ps','-p',str(info['pid']),'-o','pgid='],capture_output=True,text=True,check=True).stdout.strip()
    assert group==str(info['pid']),'Startup watchdog must be confined to its own job group'
    import urllib.request
    with urllib.request.urlopen(f"http://127.0.0.1:{info['port']}/v1/connections") as reply:
        profiles=json.load(reply)['agents']
    assert profiles['codex']['profile']==str(Path(os.environ['CODEX_HOME'])/'hooks.json')
    assert profiles['claude']['profile']==str(Path(os.environ['CLAUDE_CONFIG_DIR'])/'settings.json')
    report['custom_hook_profiles_restored_in_worker']=True
    with demand.gate(directory):
        current=demand.config(directory);current['hold_until']=0;demand.atomic(directory/'demand.json',current)
    # Real default 60-second grace, with no display. No shortened production timer.
    wait(lambda:not control(directory,'ping'),80)
    wait(lambda:not demand.read(directory/'runtime.json',{}).get('ready'),5)
    def group_gone():
        try:os.killpg(info['pid'],0);return False
        except ProcessLookupError:return True
    wait(group_gone,5)
    assert not list((directory/'wake').glob('*/run'))
    report['idle_exit_with_no_display']=True
    report['no_process_group_at_rest']=True
    invoke('pause')
    assert not demand.enqueue_signal(directory,Signal('codex','blocked','prompt'))
    report['pause_blocks_ingress']=True
    invoke('resume')
    current=demand.config(directory);gift.verified_worker(directory,current)
    report['resume_verified']=True
    control(directory,'stop')  # The browser Stop action's 'stopping' state.
    wait(lambda:demand.config(directory).get('paused'))
    invoke('resume')
    current=demand.config(directory);gift.verified_worker(directory,current)
    report['browser_stop_resume_verified']=True

    # Fail after the attempted generation registered; compensation must unload it.
    from unittest.mock import patch
    saved_generation=current['generation']
    try:
        with patch.object(gift,'verified_worker',side_effect=RuntimeError('injected activation failure')):
            gift.setup(no_open=True)
    except RuntimeError as error:
        assert 'injected activation failure' in str(error)
    else:raise AssertionError('Fault injection did not fail')
    current=demand.config(directory)
    assert current['generation']==saved_generation
    gift.verified_worker(directory,current)
    assert not (directory/'transaction.json').exists()
    report['failed_upgrade_restored_runtime_and_job']=True
    invoke('pause')

    # The target interpreter cannot load even stdlib: the shell must still cap retries.
    pointer=(root/'current-release').read_bytes()
    replace(root/'current-release',b'missing-interpreter\n',0o600)
    current=demand.rotate(directory,current['generation'],allow_paused=True)
    enqueue(directory,Signal('codex','retained','prompt'),{'awake':demand.awake_time(),'epoch':runtime['epoch']})
    assert demand.activate(directory,current)
    wait(lambda:(directory/'tripped'/current['generation']).exists(),75)
    assert pending(directory)
    assert not list((directory/'wake').glob('*/run'))
    assert int((directory/'starts'/current['generation']).read_text())==3
    report['missing_interpreter_three_attempts_and_backlog']=True
    replace(root/'current-release',pointer,0o600)
    invoke('retry')
    current=demand.config(directory);gift.verified_worker(directory,current)
    wait(lambda:not pending(directory))
    report['explicit_repair_replays_backlog']=True
    report['public_cli_commands']=True
except BaseException:
    print('Completed native checks:',json.dumps(report))
    print('Activation diagnostic:',json.dumps(demand.read(directory/'activation-error.json')))
    print('Current generation:',json.dumps({k:v for k,v in demand.config(directory).items() if k in {'version','generation','activation','enabled','paused'}}))
    print((directory/'host.log').read_text(errors='replace')[-10000:] if (directory/'host.log').exists() else 'No host log')
    raise
finally:
    try:invoke('uninstall')
    except Exception:
        print((directory/'host.log').read_text(errors='replace')[-10000:] if (directory/'host.log').exists() else 'No host log')
        raise
Path('demand-ci.json').write_text(json.dumps(report,indent=2))
