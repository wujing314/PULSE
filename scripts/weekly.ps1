$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$run = Join-Path $root 'outputs/weekly-run'
New-Item -ItemType Directory -Force $run | Out-Null
Push-Location $run
try {
    $argsList = @('--is_training',1,'--root_path','../../all_datasets/','--data_path','ETTh1.csv',
        '--model_id','ETTh1_96_96','--model','PULSE','--data','ETTh1','--features','M',
        '--seq_len',96,'--pred_len',96,'--enc_in',7,'--time_dim',1,'--dsa',1,'--dsb',1,
        '--ksize',5,'--d_model',16,'--inv_len',96,'--patch_size',24,'--rec_lambda',0,
        '--auxi_lambda',1,'--train_epochs',30,'--patience',5,'--gpu',0,'--freq','h',
        '--itr',1,'--batch_size',256,'--learning_rate',0.005,'--num_workers',0,'--random_seed',2024)
    python -u ../../run.py @argsList | Tee-Object -FilePath training.log
    if ($LASTEXITCODE -ne 0) { throw 'Training failed' }
} finally {
    Pop-Location
}
