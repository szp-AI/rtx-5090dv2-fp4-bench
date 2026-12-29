"""Build a separate source tree for offline review. No in-place edits or launches."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys

ORIGINAL = {
    'r60':'aa2cad22eb4febee1f4935c3ff7f54339c44e36dd36a945f297f6e6979de5708',
    'r61':'1f6572af49f9d1623940b876f91f8c223c70d161529998b28cef5b6375e68542',
    'r62':'1491193969d6103672e55745881abdb60cb178e24a163955326f2cf6002157f7',
    'r63':'31f3e01622183d4ce6a7de967240aba4ffd37173a2974691ec749d5d946da01f',
}
FIXED = {
    'r60':'aa2cad22eb4febee1f4935c3ff7f54339c44e36dd36a945f297f6e6979de5708',
    'r61':'130cf78a7b40b510dd0f11e3e26b30b29d505019ee7150c6b1fb011cf4cadd27',
    'r62':'872956dff76a4c016739fe6eb97fb5b54a2888344ac0a993a74164e9df9ece74',
    'r63':'8ee2cb0be98ccd90307afbadb12ef6b6a6c245387720407385712a13e1bd0339',
}
WAVE = 'r38/g1/wave01/waves.json.gz'


def need(ok, why):
    if not ok:
        raise ValueError(why)


def digest(b):
    return sha256(b).hexdigest()


def load(file, checksum):
    need(file.is_file() and not file.is_symlink(), file.name)
    b = file.read_bytes()
    need(digest(b) == checksum, file.name)
    return b


def patch(folder, files, pins):
    def edit(name, old, new):
        data = files[name]
        need(data.count(old.encode()) == 1, name)
        files[name] = data.replace(old.encode(), new.encode())

    if folder == 'r61':
        edit('device.py', "need(0<n.value and n.value*g['nt']<=1536,'capacity')",
             """need(0<n.value and n.value*g['nt']<=1536,'capacity')
        need(n.value*g['nt']*g['reg']<=65536,'register capacity')""")
        edit('review.py', "for k,b in caps.items():need(type(b) is int and 0<b*arms[k]['nt']<=1536,'resident capacity')",
             """for k,b in caps.items():
        need(type(b) is int and 0<b*arms[k]['nt']<=1536,'resident capacity')
        need(b*arms[k]['nt']*arms[k]['reg']<=65536,'register capacity')""")
        edit('balance.py', "    need(doc['device_capacity']==",
             """    need(all(type(n) is int for n in doc['device_capacity'].values()),'capacity type')
    need(doc['device_capacity']==""")
        edit('independent.cjs', '  assert.equal(d.input_contract,sha(head));',
             """  assert.equal(d.input_contract,sha(head));
  assert.deepEqual(Object.keys(d.device_capacity).sort(),arms);
  for(const k of arms){
    const n=d.device_capacity[k],{nt,reg}=plan.arms[k];
    assert(Number.isSafeInteger(n)&&n>0&&n<=Math.floor(1536/nt));
    assert(n<=Math.floor(65536/(nt*reg)),'register capacity');
  }""")
        edit('balanced.cjs', "  for(const t of ['q0',d.pick])assert.equal(d.device_capacity",
             """  assert.deepEqual(Object.keys(d.device_capacity).sort(),['q0',d.pick].sort());
  for(const t of ['q0',d.pick])assert.equal(d.device_capacity""")
    elif folder in ('r62','r63'):
        suffix, module = ('12','triple.py') if folder == 'r62' else ('24','wide.py')
        js = 'independent'+suffix+'.cjs'
        for name in (js, module):
            edit(name, ORIGINAL['r61'], pins['r61'])
        if folder == 'r63':
            edit(module, ORIGINAL['r62'], pins['r62'])
        edit('audit'+suffix+'.py', "        occupancy[k]=a*m['nt']//32",
             """        need(a*m['nt']*m['reg']<=65536,'register capacity')
        occupancy[k]=a*m['nt']//32""")
        edit(js, 'assert(capacity[k]<=48);',
             """assert(capacity[k]<=48);
    assert(n<=Math.floor(65536/(plan.arms[k].nt*plan.arms[k].reg)),'register capacity');""")


def build(src, dest, revised=True):
    # Read only locked public inputs. Build and check all bytes before writing.
    data = {WAVE:load(src/WAVE,'d815c0bb6d2d1b80a157363a758f90e1ac6c5cc8e3bccc19bf61dfe40936324c')}
    pins = {}
    for folder, pin in ORIGINAL.items():
        manifest = load(src/folder/'SHA256SUMS', pin)
        files = {}
        for line in manifest.decode('ascii').splitlines():
            h,k = line.split('  ')
            need(Path(k).name == k and k not in files, 'manifest')
            files[k] = load(src/folder/k, h)
        if revised:
            patch(folder, files, pins)
        for k,b in files.items():
            data[folder+'/'+k] = b
        locked = ''.join(digest(b)+'  '+k+'\n' for k,b in files.items()).encode()
        pins[folder] = digest(locked)
        data[folder+'/SHA256SUMS'] = locked
    need(pins == (FIXED if revised else ORIGINAL), 'unexpected tree')
    dest.mkdir()
    for k,b in data.items():
        f = dest/k
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open('xb') as out:
            out.write(b)
        load(f, digest(b))
    return pins


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('release',type=Path)
    cli.add_argument('new_directory',type=Path)
    args = cli.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'python -I -B')
    print(build(args.release,args.new_directory))
