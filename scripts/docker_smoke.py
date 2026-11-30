"""Real Docker integration gates using only trusted, repository-owned test sources."""
from autogenesis.coding import CodeRejected,DockerSandbox,SEED_SOURCES,evaluate


def main():
    sandbox = DockerSandbox()
    if not sandbox.available():
        raise SystemExit('Docker/image unavailable: integration gate cannot pass')
    total=0
    for challenge,source in enumerate(SEED_SOURCES):
        for independent in (False,True):
            result=evaluate(source,challenge,20261130,sandbox,independent=independent)
            if not result['all_passed']:
                raise AssertionError((challenge,independent,result))
            total+=result['total']
    # The result shape is correct, but integer-valued booleans are not JSON booleans.
    # Explicit trusted fixture; no dependence on the seed's formatting.
    wrong='def solve(data):\n    return 0\n'
    if evaluate(wrong,2,7,sandbox)['passed'] != 0:
        raise AssertionError('type-confused output accepted')
    try:
        sandbox.execute('def solve(data):\n    print("x" * 300000)\n    return data\n',[[1]])
    except CodeRejected as exc:
        if 'output exceeded' not in str(exc):
            raise AssertionError(f'wrong failure: {exc}') from exc
    else:
        raise AssertionError('output flood accepted')
    print(f'PASS: {total} trusted seed oracle cases in 12 real containers; type confusion and output flooding rejected')


if __name__=='__main__':
    main()
