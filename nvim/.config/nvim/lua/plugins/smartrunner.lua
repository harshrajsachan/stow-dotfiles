return {
  'harshrajsachan/smartrunner.nvim',
  config = function()
    require('smartrunner').setup {
      runners = require('smartrunner.languages').get(),
    }
  end,
}
