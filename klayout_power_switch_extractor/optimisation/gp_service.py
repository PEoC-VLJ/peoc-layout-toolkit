"""SA-010 Gaussian-process service, run ONLY in the isolated, pinned CPU environment (validation/sa010/gp_env:
scikit-learn 1.9.1, numpy 2.4.6, scipy 1.18.1), as a separate process: python -I gp_service.py in.json out.json.
Never imported by the KLayout GUI or the extraction runtime (it imports nothing from this package).

Model (SA-010 Checkpoint 1 decision, section 3): inputs normalised to [0, 1] by the declared variable bounds (done by the
caller), targets normalised (normalize_y), kernel  C * Matern(nu=2.5, ONE isotropic length scale) + White, bounded
hyperparameters, jitter alpha, deterministic restarts (random_state = seed). No ARD (23 variables, <= ~25 points).
Input JSON: X (m x d), y (m), Xc (k x d), seed, optional noise_bounds, length_bounds, restarts.
Output JSON: status, mean, std (original units), kernel (fitted), log_marginal_likelihood, versions, warnings."""
import json
import sys
import time
import warnings


def fit_predict(X, y, Xc, seed, *, length_bounds=(1e-2, 1e2), noise_bounds=(1e-8, 1e-1), restarts=3, alpha=1e-10):
    import numpy as np
    import sklearn
    from sklearn.gaussian_process import GaussianProcessRegressor
    from sklearn.gaussian_process.kernels import ConstantKernel, Matern, WhiteKernel
    X = np.asarray(X, float); y = np.asarray(y, float); Xc = np.asarray(Xc, float) if len(Xc) else np.zeros((0, X.shape[1]))
    k = (ConstantKernel(1.0, (1e-3, 1e3)) * Matern(length_scale=1.0, length_scale_bounds=tuple(length_bounds), nu=2.5)
         + WhiteKernel(1e-4, tuple(noise_bounds)))
    gp = GaussianProcessRegressor(kernel=k, alpha=alpha, normalize_y=True, n_restarts_optimizer=int(restarts), random_state=int(seed))
    t = time.time()
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter('always')
        gp.fit(X, y)
        m, s = gp.predict(Xc, return_std=True) if len(Xc) else (np.zeros(0), np.zeros(0))
        mt, st = gp.predict(X, return_std=True)
    if not (np.all(np.isfinite(m)) and np.all(np.isfinite(s))):
        return dict(status='NON_FINITE_PREDICTION')
    return dict(status='OK', mean=m.tolist(), std=s.tolist(), train_mean=mt.tolist(), train_std=st.tolist(),
                kernel=str(gp.kernel_), theta=gp.kernel_.theta.tolist(), log_marginal_likelihood=float(gp.log_marginal_likelihood_value_),
                fit_s=time.time() - t, n_train=int(len(y)), dims=int(X.shape[1]),
                warnings=sorted({f'{x.category.__name__}: {str(x.message)[:160]}' for x in w}),
                versions=dict(sklearn=sklearn.__version__, numpy=np.__version__))


def main(fi, fo):
    d = json.loads(open(fi, encoding='utf8').read())
    opts = {k: d[k] for k in ('length_bounds', 'noise_bounds', 'restarts', 'alpha') if k in d}
    try:
        out = fit_predict(d['X'], d['y'], d['Xc'], d.get('seed', 0), **opts)
    except Exception as exc:
        out = dict(status='GP_FIT_FAILED', error=f'{type(exc).__name__}: {exc}')
    open(fo, 'w', encoding='utf8').write(json.dumps(out))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
